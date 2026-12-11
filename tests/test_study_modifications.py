from playwright.sync_api import Page, expect
from orthanc_api_client import OrthancApiClient
from helpers import *
import pytest
import pathlib

here = pathlib.Path(__file__).parent.resolve()

CONFIG_NAME = "study_modifications"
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

# === TESTS ===

# 1. Edit study tags to create a modified copy
def test_create_modified_study_copy(page: Page, orthanc_api: OrthancApiClient, init_test):
    original_study_id = orthanc_api.studies.find({"PatientID": "TEST_1"})[0].orthanc_id

    # Modify the study to create a modified copy with new tag values, insert a new tag, and remove an existing tag
    modify_study(
        page=page,
        study_id=original_study_id,
        modify_tags={
            "PatientBirthDate": "19500630",
            "PatientID": "TEST_2",
            "PatientName": "Test2",
            "AccessionNumber": "2345",
            "StudyDate": "20150101",
            "StudyID": "2"
        },
        insert_tags={"InstitutionName": "MY"},
        remove_tags=["StudyDescription"],
        action="Modify Study tags",
        mode="modifyDuplicate"
    )

    # Confirm that there are now 2 studies in the study list
    page.goto("/ui/app/filtered-studies")
    expect(get_collapsed_studies(page)).to_have_count(2, timeout=2000)

    # Confirm the modified copy has the expected tag values
    copied_study_id = orthanc_api.studies.find({"PatientID": "TEST_2"})[0].orthanc_id
    copied_patient_main_tags = orthanc_api.studies.get(copied_study_id).patient_main_dicom_tags
    copied_study_main_tags = orthanc_api.studies.get(copied_study_id).main_dicom_tags

    assert copied_patient_main_tags.get("PatientBirthDate") == "19500630"
    assert copied_patient_main_tags.get("PatientID") == "TEST_2"
    assert copied_patient_main_tags.get("PatientName") == "Test2"
    assert copied_study_main_tags.get("StudyDate") == "20150101"
    assert copied_study_main_tags.get("AccessionNumber") == "2345"
    assert copied_study_main_tags.get("StudyID") == "2"
    assert copied_study_main_tags.get("InstitutionName") == "MY"
    assert "StudyDescription" not in copied_study_main_tags


# 2. Edit study tags 'in place'
def test_modify_study_in_place(page: Page, orthanc_api: OrthancApiClient):
    source_study_id = orthanc_api.studies.find({"PatientID": "TEST_2"})[0].orthanc_id
    source_study_main_tags = orthanc_api.studies.get(source_study_id).main_dicom_tags

    # Modify the study in place, changing the StudyDate
    modify_study(
        page=page,
        study_id=source_study_id,
        modify_tags={"StudyDate": "20200101"},
        action="Modify Study tags",
        mode="modifyKeepUids"
    )

    # Confirm that there is still only 2 studies in the study list
    page.goto("/ui/app/filtered-studies")
    expect(get_collapsed_studies(page)).to_have_count(2, timeout=2000)

    # Confirm the modified study has the expected tag values
    modified_study_id = orthanc_api.studies.find({"PatientID": "TEST_2"})[0].orthanc_id
    modified_study_main_tags = orthanc_api.studies.get(modified_study_id).main_dicom_tags
    assert modified_study_main_tags["StudyDate"] == "20200101"
    assert modified_study_main_tags["StudyInstanceUID"] == source_study_main_tags["StudyInstanceUID"]


# 3. Edit study tags, can not be used to edit a patient who already has other studies
def test_reject_change_to_existing_patient_id(page: Page, orthanc_api: OrthancApiClient):
    source_study_id = orthanc_api.studies.find({"PatientID": "TEST_2"})[0].orthanc_id

    # Changing TEST_2 to the existing TEST_1 patient must be rejected in every mode
    for mode_value in ["modifyNewUids", "modifyKeepUids", "modifyDuplicate"]:
        page.goto("/ui/app/filtered-studies?PatientID=TEST_2")
        expect(get_collapsed_studies(page)).to_have_count(1, timeout=2000)
        expand_first_study(page)

        # Try to modify the study
        page.locator(f"#modify-button-{source_study_id}").click()
        page.locator("#modify-button-any-tags-in-one-study").click()
        fill_tag(page, "PatientID", "TEST_1")
        page.locator(f"#{mode_value}").click()
        page.locator("#modify-footer-button-modify").click()
        expect(page.locator(".alert-danger")).to_contain_text("another patient with the same PatientID already exists")


# 4. Edit study tags, can be used to create a new patient
def test_create_second_patient_copy(page: Page, orthanc_api: OrthancApiClient):
    source_study_id = orthanc_api.studies.find({"PatientID": "TEST_2"})[0].orthanc_id

    # Create a modified copy of the study with a new PatientID (TEST_3)
    modify_study(
        page=page,
        study_id=source_study_id,
        modify_tags={"PatientID": "TEST_3", "PatientName": "Test3"},
        action="Modify Study tags",
        mode="modifyDuplicate"
    )

    # Confirm that there are now 3 studies in the study list
    page.goto("/ui/app/filtered-studies")
    expect(get_collapsed_studies(page)).to_have_count(3, timeout=2000)

    # Confirm the modified copy has the expected tag values
    copied_study_id = orthanc_api.studies.find({"PatientID": "TEST_3"})[0].orthanc_id
    copied_patient_tags = orthanc_api.studies.get(copied_study_id).patient_main_dicom_tags
    assert copied_patient_tags["PatientID"] == "TEST_3"
    assert copied_patient_tags["PatientName"] == "Test3"


# 5. Attach study to a non existing patient, should reject the change
def test_reject_change_to_nonexistent_patient(page: Page, orthanc_api: OrthancApiClient):
    source_study_id = orthanc_api.studies.find({"PatientID": "TEST_1"})[0].orthanc_id
    page.goto("/ui/app/filtered-studies?PatientID=TEST_1")
    expand_first_study(page)

    # Try to modify the study
    page.locator(f"#modify-button-{source_study_id}").click()
    page.get_by_role("button", name="Change patient", exact=True).click()
    fill_tag(page, "PatientID", "NO_SUCH_PATIENT")
    page.locator("#modify-footer-button-modify").click()
    expect(page.locator(".alert-danger")).to_contain_text("no patient found with this PatientID")

    # Confirm that there is still only 3 studies in the study list
    page.goto("/ui/app/filtered-studies")
    expect(get_collapsed_studies(page)).to_have_count(3, timeout=2000)


# 6. Attach study to an existing patient, keep DICOM UIDs
def test_attach_study_to_existing_patient_keep_uids(page: Page, orthanc_api: OrthancApiClient):
    source_study_id = orthanc_api.studies.find({"PatientID": "TEST_3"})[0].orthanc_id

    # Attach TEST_3 to TEST_1 while keeping the original DICOM UIDs
    modify_study(
        page=page,
        study_id=source_study_id,
        modify_tags={"PatientID": "TEST_1"},
        action="Change patient",
        mode="modifyKeepUids"
    )

    # Confirm TEST_1 has 2 studies and TEST_3 no longer exists
    page.goto("/ui/app/filtered-studies?PatientID=TEST_1")
    expect(get_collapsed_studies(page)).to_have_count(2, timeout=2000)
    page.goto("/ui/app/filtered-studies?PatientID=TEST_3")
    expect(get_collapsed_studies(page)).to_have_count(0, timeout=2000)


# 7. Edit patient birth date in multiple studies
def test_modify_patient_birth_date_in_all_studies(page: Page, orthanc_api: OrthancApiClient):
    source_study_id = orthanc_api.studies.find({"PatientID": "TEST_1"})[0].orthanc_id

    # Modify PatientBirthDate for all TEST_1 studies
    modify_study(
        page=page,
        study_id=source_study_id,
        modify_tags={"PatientBirthDate": "19100101"},
        action="Modify Patient tags",
        mode="modifyKeepUids"
    )

    # Confirm that all TEST_1 studies have the updated PatientBirthDate
    studies = orthanc_api.studies.find({"PatientID": "TEST_1"})
    assert len(studies) > 0, "No studies found for PatientID TEST_1"
    for study in studies:
        assert study.patient_main_dicom_tags["PatientBirthDate"] == "19100101"


# 8. Edit patient ID in multiple studies
def test_modify_patient_id_in_all_studies(page: Page, orthanc_api: OrthancApiClient):
    source_study_id = orthanc_api.studies.find({"PatientID": "TEST_1"})[0].orthanc_id

    # Modify PatientID for all TEST_1 studies to TEST_4, in place
    modify_study(
        page=page,
        study_id=source_study_id,
        modify_tags={"PatientID": "TEST_4"},
        action="Modify Patient tags",
        mode="modifyKeepUids"
    )

    # Confirm that all TEST_1 studies have been updated to TEST_4 and that there are no remaining TEST_1 studies
    page.goto("/ui/app/filtered-studies?PatientID=TEST_1")
    expect(get_collapsed_studies(page)).to_have_count(0, timeout=2000)
    page.goto("/ui/app/filtered-studies?PatientID=TEST_4")
    expect(get_collapsed_studies(page)).to_have_count(2, timeout=2000)


# 9. Duplicate patient ID in multiple studies
def test_duplicate_patient_study_with_new_patient_id(page: Page, orthanc_api: OrthancApiClient):
    source_study_id = orthanc_api.studies.find({"PatientID": "TEST_4"})[0].orthanc_id
    page.goto("/ui/app/filtered-studies?PatientID=TEST_4")

    # Change the PatientID for all TEST_4 studies to TEST_1, creating a duplicate of the studies
    modify_study(
        page=page,
        study_id=source_study_id,
        modify_tags={"PatientID": "TEST_1"},
        action="Modify Patient tags",
        mode="modifyDuplicate"
    )

    # Confirm that TEST_1 received copies while TEST_4 remains unchanged
    page.goto("/ui/app/filtered-studies?PatientID=TEST_1")
    expect(get_collapsed_studies(page)).to_have_count(2, timeout=2000)
    page.goto("/ui/app/filtered-studies?PatientID=TEST_4")
    expect(get_collapsed_studies(page)).to_have_count(2, timeout=2000)


# 10. Anonymize study
def test_anonymize_study_keeps_original(page: Page, orthanc_api: OrthancApiClient):
    source_studies = orthanc_api.studies.find({"PatientID": "TEST_1"})
    source_study = next(study for study in source_studies if study.main_dicom_tags.get("StudyDescription"))
    source_study_id = source_study.orthanc_id
    source_study_uid = orthanc_api.studies.get(source_study_id).main_dicom_tags["StudyInstanceUID"]

    # Anonymize the study, changing the StudyDescription
    anonymized_patient_id = anonymize_study(
        page=page,
        study_id=source_study_id,
        anonymize_tags={"StudyDescription": "Anonymized study"}
    )

    page.goto("/ui/app/filtered-studies?StudyDescription=Anonymized%20study&order-by=Metadata,LastUpdate,DESC")
    assert orthanc_api.studies.get(source_study_id)
    expect(get_collapsed_studies(page)).to_have_count(1, timeout=2000)

    # Check the anonymized study has been created, the original study is still present
    assert orthanc_api.studies.get(source_study_id)
    anonymized_study_id = orthanc_api.studies.find({"PatientID": anonymized_patient_id})[0].orthanc_id
    anonymized_study_uid = orthanc_api.studies.get(anonymized_study_id).main_dicom_tags["StudyInstanceUID"]
    assert anonymized_study_uid != source_study_uid