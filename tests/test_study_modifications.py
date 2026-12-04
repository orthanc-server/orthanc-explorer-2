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

def get_studies(orthanc_api: OrthancApiClient):
    return orthanc_api.get_json("studies?expand")


def get_studies_for_patient(studies, patient_id):
    return [
        study for study in studies
        if study["PatientMainDicomTags"]["PatientID"] == patient_id
    ]


def get_study_for_patient(studies, patient_id):
    matching_studies = get_studies_for_patient(studies, patient_id)
    assert len(matching_studies) == 1
    return matching_studies[0]


def open_study_modification(page, study_id):
    page.reload(wait_until="networkidle")
    page.locator(f"[data-bs-target='#study-details-{study_id}']").first.click()
    page.locator(f"[data-bs-target='#modify-modal-{study_id}']").click()
    return page.locator(f"#modify-modal-{study_id}")


def open_study_anonymization(page, study_id):
    page.reload(wait_until="networkidle")
    page.locator(f"[data-bs-target='#study-details-{study_id}']").first.click()
    page.locator(f"[data-bs-target='#anonymize-modal-{study_id}']").click()
    return page.locator(f"#anonymize-modal-{study_id}")


def fill_tag(modal, tag, value):
    tag_row = modal.locator(".row").filter(has_text=tag).first
    tag_input = tag_row.locator("input")
    tag_input.fill(value)
    if "date" in tag.lower():
        tag_input.press("Enter")
        tag_input.press("Tab")


def wait_for_job_completion(modal):
    expect(modal.locator(".progress-bar.bg-success")).to_have_attribute(
        "style", "width: 100%;", timeout=30000
    )


def submit_modification(modal):
    modal.get_by_role("button", name="Modify", exact=True).click()
    wait_for_job_completion(modal)


@pytest.fixture(scope="module")
def study_state(orthanc_api: OrthancApiClient):
    orthanc_api.delete_all_content()
    orthanc_api.upload_file(here / "stimuli/TEST_1/10.dcm")
    orthanc_api.upload_file(here / "stimuli/TEST_1/12.dcm")

    original_study = get_study_for_patient(get_studies(orthanc_api), "TEST_1")
    return {"original_id": original_study["ID"]}


# === TESTS ===

# 1. Edit study tags to create a modified copy:
def test_create_modified_study_copy(
    page: Page, study_state: dict, orthanc_api: OrthancApiClient
):
    page.reload(wait_until="networkidle")
    expect(get_collapsed_studies(page)).to_have_count(1)

    original_study_id = study_state["original_id"]

    # Create TEST_2 as a modified copy of TEST_1.
    modal = open_study_modification(page, original_study_id)
    modal.get_by_text("Modify Study tags", exact=False).click()
    fill_tag(modal, "PatientBirthDate", "19500630")
    fill_tag(modal, "PatientID", "TEST_2")
    fill_tag(modal, "PatientName", "Test2")
    fill_tag(modal, "AccessionNumber", "2345")
    fill_tag(modal, "StudyDate", "20150101")
    fill_tag(modal, "StudyID", "2")
    modal.locator("#dropdownInsertTag").click()
    modal.get_by_text("InstitutionName", exact=True).click()
    fill_tag(modal, "InstitutionName", "MY")
    modal.locator(".row").filter(has_text="StudyDescription").first.locator(
        "button[title='Remove tag']"
    ).click()
    modal.locator("#modifyDuplicate").check()
    submit_modification(modal)

    studies = get_studies(orthanc_api)
    assert len(studies) == 2
    copied_study = get_study_for_patient(studies, "TEST_2")
    assert copied_study["PatientMainDicomTags"]["PatientName"] == "Test2"
    assert copied_study["PatientMainDicomTags"]["PatientBirthDate"] == "19500630"
    assert copied_study["MainDicomTags"]["StudyDate"] == "20150101"
    assert copied_study["MainDicomTags"]["AccessionNumber"] == "2345"
    assert "StudyDescription" not in copied_study["MainDicomTags"]
    assert copied_study["MainDicomTags"]["InstitutionName"] == "MY"
    study_state["copied_id"] = copied_study["ID"]


# 2. Edit study tags 'in place':
def test_modify_study_in_place(
    page: Page, study_state: dict, orthanc_api: OrthancApiClient
):
    copied_study_id = study_state["copied_id"]

    # Modify the copy in place while keeping its DICOM UIDs.
    copied_study = orthanc_api.get_json(f"studies/{copied_study_id}")
    copied_uid = copied_study["MainDicomTags"]["StudyInstanceUID"]
    modal = open_study_modification(page, copied_study_id)
    modal.get_by_text("Modify Study tags", exact=False).click()
    fill_tag(modal, "StudyDate", "20200101")
    modal.locator("#modifyKeepUids").check()
    submit_modification(modal)

    modified_study = orthanc_api.get_json(f"studies/{copied_study_id}")
    assert modified_study["MainDicomTags"]["StudyDate"] == "20200101"
    assert modified_study["MainDicomTags"]["StudyInstanceUID"] == copied_uid


# 3. Edit study tags, can not be used to edit a patient who already has other studies
def test_reject_change_to_existing_patient_id(page: Page, study_state: dict):
    copied_study_id = study_state["copied_id"]

    # Changing TEST_2 to the existing TEST_1 patient must be rejected in every mode.
    for mode_id in ["modifyNewUids", "modifyKeepUids", "modifyDuplicate"]:
        modal = open_study_modification(page, copied_study_id)
        modal.get_by_text("Modify Study tags", exact=False).click()
        fill_tag(modal, "PatientID", "TEST_1")
        modal.locator(f"#{mode_id}").check()
        modal.get_by_role("button", name="Modify", exact=True).click()
        expect(modal.locator(".alert-danger")).to_contain_text(
            "another patient with the same PatientID already exists"
        )
        modal.get_by_role("button", name="Cancel", exact=True).click()
        expect(modal).to_be_hidden()


# 4. Edit study tags, can be used to create a new patient
def test_create_second_patient_copy(
    page: Page, study_state: dict, orthanc_api: OrthancApiClient
):
    copied_study_id = study_state["copied_id"]

    # Create TEST_3 as another modified copy of TEST_2.
    modal = open_study_modification(page, copied_study_id)
    modal.get_by_text("Modify Study tags", exact=False).click()
    fill_tag(modal, "PatientID", "TEST_3")
    fill_tag(modal, "PatientName", "Test3")
    modal.locator("#modifyDuplicate").check()
    submit_modification(modal)

    studies = get_studies(orthanc_api)
    assert len(studies) == 3
    assert {
        study["PatientMainDicomTags"]["PatientID"] for study in studies
    } == {"TEST_1", "TEST_2", "TEST_3"}


# 5. Attach study to a non existing patient
def test_reject_change_to_nonexistent_patient(page: Page, study_state: dict):
    # Change patient must reject a target PatientID that does not exist.
    modal = open_study_modification(page, study_state["copied_id"])
    modal.get_by_role("button", name="Change patient", exact=True).click()
    fill_tag(modal, "PatientID", "NO_SUCH_PATIENT")
    modal.get_by_role("button", name="Modify", exact=True).click()
    expect(modal.locator(".alert-danger")).to_contain_text(
        "no patient found with this PatientID"
    )


# 6. Attach study to an existing patient, keep DICOM UIDs
def test_attach_study_to_existing_patient_keep_uids(
    page: Page, orthanc_api: OrthancApiClient
):
    test3_study = get_study_for_patient(get_studies(orthanc_api), "TEST_3")
    test3_uid = test3_study["MainDicomTags"]["StudyInstanceUID"]

    modal = open_study_modification(page, test3_study["ID"])
    modal.get_by_role("button", name="Change patient", exact=True).click()
    fill_tag(modal, "PatientID", "TEST_1")
    modal.locator("#modifyKeepUids").check()
    modal.get_by_role("button", name="Modify", exact=True).click()
    modal.get_by_role("button", name="Select", exact=True).click()
    wait_for_job_completion(modal)

    studies = get_studies(orthanc_api)
    assert len(get_studies_for_patient(studies, "TEST_1")) == 2
    assert not get_studies_for_patient(studies, "TEST_3")
    moved_study = next(
        study
        for study in studies
        if study["MainDicomTags"]["StudyInstanceUID"] == test3_uid
    )
    assert moved_study["PatientMainDicomTags"] == get_studies_for_patient(
        studies, "TEST_1"
    )[0]["PatientMainDicomTags"]


# 7. Edit patient birth date in multiple studies
def test_modify_patient_birth_date_in_all_studies(
    page: Page, orthanc_api: OrthancApiClient
):
    test1_study = get_studies_for_patient(get_studies(orthanc_api), "TEST_1")[0]
    modal = open_study_modification(page, test1_study["ID"])
    modal.get_by_role("button", name="Modify Patient tags", exact=True).click()
    fill_tag(modal, "PatientBirthDate", "19100101")
    modal.locator("#modifyKeepUids").check()
    submit_modification(modal)

    for study in get_studies_for_patient(get_studies(orthanc_api), "TEST_1"):
        assert study["PatientMainDicomTags"]["PatientBirthDate"] == "19100101"


# 8. Edit patient ID in multiple studies
def test_modify_patient_id_in_all_studies(
    page: Page, orthanc_api: OrthancApiClient
):
    test1_study = get_studies_for_patient(get_studies(orthanc_api), "TEST_1")[0]
    modal = open_study_modification(page, test1_study["ID"])
    modal.get_by_role("button", name="Modify Patient tags", exact=True).click()
    fill_tag(modal, "PatientID", "TEST_4")
    modal.locator("#modifyKeepUids").check()
    submit_modification(modal)

    assert not get_studies_for_patient(get_studies(orthanc_api), "TEST_1")
    assert len(get_studies_for_patient(get_studies(orthanc_api), "TEST_4")) == 2


# 9. Duplicate patient ID in multiple studies
def test_duplicate_patient_study_with_new_patient_id(
    page: Page, orthanc_api: OrthancApiClient
):
    test4_study = get_studies_for_patient(get_studies(orthanc_api), "TEST_4")[0]
    modal = open_study_modification(page, test4_study["ID"])
    modal.get_by_role("button", name="Modify Patient tags", exact=True).click()
    fill_tag(modal, "PatientID", "TEST_1")
    modal.locator("#modifyDuplicate").check()
    submit_modification(modal)

    studies = get_studies(orthanc_api)
    assert len(get_studies_for_patient(studies, "TEST_1")) == 2
    assert len(get_studies_for_patient(studies, "TEST_4")) == 2


# 10. Anonymize study, keep original study
def test_anonymize_study_keeps_original(
    page: Page, orthanc_api: OrthancApiClient
):
    original_studies = get_studies(orthanc_api)
    original_count = len(original_studies)
    original_uids = {
        study["MainDicomTags"]["StudyInstanceUID"] for study in original_studies
    }
    study_with_description = next(
        study
        for study in original_studies
        if "StudyDescription" in study["MainDicomTags"]
    )
    study_id = study_with_description["ID"]

    modal = open_study_anonymization(page, study_id)
    fill_tag(modal, "StudyDescription", "Anonymized study")
    modal.get_by_role("button", name="Anonymize", exact=True).click()
    wait_for_job_completion(modal)

    studies = get_studies(orthanc_api)
    assert len(studies) == original_count + 1
    assert original_uids.issubset(
        {study["MainDicomTags"]["StudyInstanceUID"] for study in studies}
    )