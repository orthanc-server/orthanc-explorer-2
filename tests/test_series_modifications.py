from playwright.sync_api import Page, expect
from orthanc_api_client import OrthancApiClient
from helpers import *
import pytest
import pathlib

here = pathlib.Path(__file__).parent.resolve()

CONFIG_NAME = "series_modifications"
COMPOSE_FILE = "docker-compose.no-auth.yml"
HAS_KEYCLOAK = False
HAS_NGINX = False

ORTHANC_CONFIG = {
    "AuthenticationEnabled": False,
    "OverwriteInstances": True,
}

# === UTILS ===

@pytest.fixture
def init_test(page: Page, orthanc_api: OrthancApiClient):
    orthanc_api.delete_all_content()
    orthanc_api.upload_file(here / "stimuli/TEST_1/10.dcm")
    orthanc_api.upload_file(here / "stimuli/TEST_1/12.dcm")
    page.reload()
    expect(get_collapsed_studies(page)).to_have_count(1, timeout=2000)
    original_study_id = orthanc_api.studies.find({"PatientID": "TEST_1"})[0].orthanc_id
    # Preparation
    # Create the "Test CT 2" study used by the series modification scenarios
    modify_study(
        page=page,
        study_id=original_study_id,
        modify_tags={
            "AccessionNumber": "2345",
            "StudyDate": "20150101",
            "StudyID": "2",
            "StudyDescription": "Test CT 2"
        },
        mode="modifyDuplicate"
    )
    page.goto("/ui/app/")
    expect(get_collapsed_studies(page)).to_have_count(2, timeout=2000)

# === TESTS ===

# 1. Edit series tags to move it to an existing study
def test_move_series_to_existing_study(page: Page, orthanc_api: OrthancApiClient, init_test):
    original_study_id = orthanc_api.studies.find({"StudyDescription": "Test CT"})[0].orthanc_id
    original_study_main_tags = orthanc_api.studies.get(original_study_id).main_dicom_tags
    copied_study_id = orthanc_api.studies.find({"StudyDescription": "Test CT 2"})[0].orthanc_id
    copied_series_id = orthanc_api.studies.get_series_ids(copied_study_id)[0]   # there's only one series in the copied study

    # Start modification process
    open_series(page, copied_study_id, copied_series_id)
    modify_button = page.locator(f'button[data-bs-target="#modify-modal-{copied_series_id}"]')
    expect(modify_button).to_be_visible(timeout=2000)
    modify_button.click()
    page.get_by_role("button", name="Change study", exact=True).click()

    # Try to move the series to StudyInstanceUID = 1.2.4, should fail because no study with that UID exists
    fill_tag(page, "StudyInstanceUID", "1.2.4")
    page.locator("#modify-footer-button-modify").click()
    expect(page.locator(".alert-danger")).to_contain_text("no study found with this StudyInstanceUID")
    page.get_by_role("button", name="Back", exact=True).click()

    # Try to move the series to StudyInstanceUID = 1.2.3, should succeed because that study exists (TEST_1)
    fill_tag(page, "StudyInstanceUID", "1.2.3")
    page.locator("#modify-footer-button-modify").click()
    wait_for_job_completion(page)

    # The series was moved into the original study
    # the empty copy should be removed
    expect(get_collapsed_studies(page)).to_have_count(1, timeout=2000)
    original_study_series_ids = orthanc_api.studies.get_series_ids(original_study_id)
    assert len(original_study_series_ids) == 2
    for series_id in original_study_series_ids:
        for instance_id in orthanc_api.series.get_instances_ids(series_id):
            instance_tags = orthanc_api.instances.get(instance_id).tags
            assert instance_tags["StudyDate"] == original_study_main_tags["StudyDate"]  # 20100630


# 2. Move a series to a new study for an existing patient
def test_move_series_to_new_study_for_existing_patient(page: Page, orthanc_api: OrthancApiClient):
    source_study_id = orthanc_api.studies.find({"StudyDescription": "Test CT"})[0].orthanc_id
    source_series_id = orthanc_api.studies.get_series_ids(source_study_id)[0]

    modify_series(
        page=page,
        study_id=source_study_id,
        series_id=source_series_id,
        action="Create new study",
        modify_tags={"PatientID": "TEST_1", "StudyDescription": "TEST CT 3"},
    )

    page.goto("/ui/app/filtered-studies?PatientID=TEST_1")
    expect(get_collapsed_studies(page)).to_have_count(2, timeout=2000)


# 3. Move a series to a new study and patient
def test_move_series_to_new_study_and_patient(page: Page, orthanc_api: OrthancApiClient):
    source_study_id = orthanc_api.studies.find({"StudyDescription": "TEST CT 3"})[0].orthanc_id
    source_series_id = orthanc_api.studies.get_series_ids(source_study_id)[0]

    modify_series(
        page=page,
        study_id=source_study_id,
        series_id=source_series_id,
        action="Create new study",
        modify_tags={
            "PatientID": "TEST_2",
            "PatientName": "Test2",
            "PatientBirthDate": "20000101",
            "StudyDescription": "TEST CT 4"
        }
    )

    page.goto("/ui/app/filtered-studies?PatientID=TEST")
    expect(get_collapsed_studies(page)).to_have_count(2, timeout=2000)
    page.goto("/ui/app/filtered-studies?StudyDescription=TEST CT 3")
    expect(get_collapsed_studies(page)).to_have_count(0, timeout=2000)


# 4. Edit series tags
def test_modify_series_tags(page: Page, orthanc_api: OrthancApiClient):
    source_study_id = orthanc_api.studies.find({"StudyDescription": "TEST CT 4"})[0].orthanc_id
    source_series_id = orthanc_api.studies.get_series_ids(source_study_id)[0]

    modify_series(
        page=page,
        study_id=source_study_id,
        series_id=source_series_id,
        modify_tags={"Modality": "CR"},
        action="Modify series tags",
        mode="modifyKeepUids"
    )

    source_series_main_tags = orthanc_api.series.get(source_series_id).main_dicom_tags
    assert source_series_main_tags["Modality"] == "CR"


# 5. Anonymize series and keep the original
def test_anonymize_series_keeps_original(page: Page, orthanc_api: OrthancApiClient):
    # study = get_study_by_description(orthanc_api, "TEST CT 4")
    # series = get_first_series(orthanc_api, study.orthanc_id)
    source_study_id = orthanc_api.studies.find({"StudyDescription": "TEST CT 4"})[0].orthanc_id
    source_series_id = orthanc_api.studies.get_series_ids(source_study_id)[0]
    series = orthanc_api.series.get(source_series_id)
    original_series_uid = series.main_dicom_tags["SeriesInstanceUID"]

    anonymized_patient_id = anonymize_series(
        page=page,
        study_id=source_study_id,
        series_id=source_series_id
    )

    # Check the anonymized series has been created, the original series is still present
    assert orthanc_api.series.get(source_series_id)
    anonymized_study_id = orthanc_api.studies.find({"PatientID": anonymized_patient_id})[0].orthanc_id
    anonymized_series_id = orthanc_api.studies.get_series_ids(anonymized_study_id)[0]
    anonymized_series = orthanc_api.series.get(anonymized_series_id)
    anonymized_series_uid = anonymized_series.main_dicom_tags["SeriesInstanceUID"]
    assert original_series_uid != anonymized_series_uid