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

def get_studies(orthanc_api: OrthancApiClient):
	return orthanc_api.get_json("studies?expand")


def get_series(orthanc_api: OrthancApiClient, study_id):
	return orthanc_api.get_json(f"studies/{study_id}/series")


def get_study_for_patient(studies, patient_id):
	matching_studies = [
		study for study in studies
		if study["PatientMainDicomTags"]["PatientID"] == patient_id
	]
	assert len(matching_studies) == 1
	return matching_studies[0]


def get_study_for_description(studies, description):
	matching_studies = [
		study for study in studies
		if study["MainDicomTags"].get("StudyDescription") == description
	]
	assert len(matching_studies) == 1
	return matching_studies[0]


def get_series_for_uid(series, series_instance_uid):
	matching_series = [
		item for item in series
		if item["MainDicomTags"]["SeriesInstanceUID"] == series_instance_uid
	]
	assert len(matching_series) == 1
	return matching_series[0]


def get_series_for_study(orthanc_api, study_id):
	series = get_series(orthanc_api, study_id)
	assert len(series) == 1
	return series[0]


def open_study_modification(page: Page, study_id):
	page.reload(wait_until="networkidle")
	page.locator(f"[data-bs-target='#study-details-{study_id}']").first.click()
	page.locator(f"#modify-button-{study_id}").click()
	return page.locator(f"#modify-modal-{study_id}")


def open_series_modification(page: Page, study_id, series_id):
	page.reload(wait_until="networkidle")
	page.locator(f"[data-bs-target='#study-details-{study_id}']").first.click()
	page.locator(f"[data-bs-target='#series-details-{series_id}']").first.click()
	page.locator(f"#modify-button-{series_id}").click()
	return page.locator(f"#modify-modal-{series_id}")


def open_series_anonymization(page: Page, study_id, series_id):
	page.reload(wait_until="networkidle")
	page.locator(f"[data-bs-target='#study-details-{study_id}']").first.click()
	page.locator(f"[data-bs-target='#series-details-{series_id}']").first.click()
	page.locator(f"[data-bs-target='#anonymize-modal-{series_id}']").click()
	return page.locator(f"#anonymize-modal-{series_id}")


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
def series_state(orthanc_api: OrthancApiClient):
	orthanc_api.delete_all_content()
	orthanc_api.upload_file(here / "stimuli/TEST_1/10.dcm")
	orthanc_api.upload_file(here / "stimuli/TEST_1/12.dcm")

	original_study = get_study_for_patient(get_studies(orthanc_api), "TEST_1")
	original_series = get_series_for_study(orthanc_api, original_study["ID"])
	return {
		"original_study_id": original_study["ID"],
		"original_study_uid": original_study["MainDicomTags"]["StudyInstanceUID"],
		"original_series_uid": original_series["MainDicomTags"]["SeriesInstanceUID"],
	}


# === TESTS ===

# 1. Edit series tags to move it to an existing study:
def test_move_series_to_existing_study(
	page: Page, series_state: dict, orthanc_api: OrthancApiClient
):
	original_study_id = series_state["original_study_id"]

	# Create the modified study used as the source in the manual test.
	modal = open_study_modification(page, original_study_id)
	modal.get_by_text("Modify Study tags", exact=False).click()
	fill_tag(modal, "AccessionNumber", "2345")
	fill_tag(modal, "StudyDate", "20150101")
	fill_tag(modal, "StudyID", "2")
	fill_tag(modal, "StudyDescription", "Test CT 2")
	modal.locator("#modifyDuplicate").check()
	submit_modification(modal)

	copied_study = get_study_for_description(get_studies(orthanc_api), "Test CT 2")
	copied_series = get_series_for_study(orthanc_api, copied_study["ID"])
	series_state["series_uid"] = copied_series["MainDicomTags"]["SeriesInstanceUID"]

	modal = open_series_modification(page, copied_study["ID"], copied_series["ID"])
	modal.get_by_role("button", name="Change study", exact=True).click()
	fill_tag(modal, "StudyInstanceUID", "1.2.4")
	modal.locator("#modify-footer-button-modify").click()
	expect(modal.locator(".alert-danger")).to_contain_text(
		"no study found with this StudyInstanceUID"
	)

	modal.get_by_role("button", name="Back", exact=True).click()
	fill_tag(modal, "StudyInstanceUID", series_state["original_study_uid"])
	submit_modification(modal)

	target_series = get_series(orthanc_api, original_study_id)
	assert len(target_series) == 2
	series_state["series_uid"] = next(
		series["MainDicomTags"]["SeriesInstanceUID"]
		for series in target_series
		if series["MainDicomTags"]["SeriesInstanceUID"]
		!= series_state["original_series_uid"]
	)
	for series in target_series:
		for instance_id in series["Instances"]:
			instance_tags = orthanc_api.get_json(
				f"instances/{instance_id}/tags?simplify"
			)
			assert instance_tags["StudyDate"] == "20100630"

	assert len(get_studies(orthanc_api)) == 1


# 2. Move a series to a new study for an existing patient:
def test_move_series_to_new_study_for_existing_patient(
	page: Page, series_state: dict, orthanc_api: OrthancApiClient
):
	original_study_id = series_state["original_study_id"]
	series = get_series_for_uid(
		get_series(orthanc_api, original_study_id), series_state["series_uid"]
	)

	modal = open_series_modification(page, original_study_id, series["ID"])
	modal.get_by_role("button", name="Create new study", exact=True).click()
	fill_tag(modal, "PatientID", "TEST_1")
	fill_tag(modal, "StudyDescription", "TEST CT 3")
	modal.locator("#modify-footer-button-modify").click()

	expect(modal).to_contain_text("Validate and select the patient to attach this study to.")
	modal.get_by_role("button", name="Select", exact=True).click()
	wait_for_job_completion(modal)

	studies = get_studies(orthanc_api)
	new_study = get_study_for_description(studies, "TEST CT 3")
	assert new_study["PatientMainDicomTags"]["PatientID"] == "TEST_1"
	assert len(
		[
			study for study in studies
			if study["PatientMainDicomTags"]["PatientID"].startswith("TEST")
		]
	) == 2


# 3. Move a series to a new study and patient:
def test_move_series_to_new_study_and_patient(
	page: Page, orthanc_api: OrthancApiClient
):
	source_study = get_study_for_description(get_studies(orthanc_api), "TEST CT 3")
	series = get_series_for_study(orthanc_api, source_study["ID"])

	modal = open_series_modification(page, source_study["ID"], series["ID"])
	modal.get_by_role("button", name="Create new study", exact=True).click()
	fill_tag(modal, "PatientID", "TEST_2")
	fill_tag(modal, "PatientName", "Test2")
	fill_tag(modal, "PatientBirthDate", "20000101")
	fill_tag(modal, "StudyDescription", "TEST CT 4")
	submit_modification(modal)

	studies = get_studies(orthanc_api)
	new_study = get_study_for_description(studies, "TEST CT 4")
	assert new_study["PatientMainDicomTags"]["PatientID"] == "TEST_2"
	assert new_study["PatientMainDicomTags"]["PatientName"] == "Test2"
	assert new_study["PatientMainDicomTags"]["PatientBirthDate"] == "20000101"
	assert not [
		study for study in studies
		if study["MainDicomTags"].get("StudyDescription") == "TEST CT 3"
	]
	assert len(
		[
			study for study in studies
			if study["PatientMainDicomTags"]["PatientID"].startswith("TEST")
		]
	) == 2


# 4. Edit series tags:
def test_modify_series_tags(page: Page, orthanc_api: OrthancApiClient):
	study = get_study_for_description(get_studies(orthanc_api), "TEST CT 4")
	series = get_series_for_study(orthanc_api, study["ID"])

	modal = open_series_modification(page, study["ID"], series["ID"])
	modal.get_by_role("button", name="Modify series tags", exact=True).click()
	fill_tag(modal, "Modality", "CR")
	submit_modification(modal)

	modified_series = get_series_for_study(orthanc_api, study["ID"])
	assert modified_series["MainDicomTags"]["Modality"] == "CR"


# 5. Anonymize series and keep the original:
def test_anonymize_series_keeps_original(page: Page, orthanc_api: OrthancApiClient):
	original_study = get_study_for_description(get_studies(orthanc_api), "TEST CT 4")
	original_series = get_series_for_study(orthanc_api, original_study["ID"])
	original_series_id = original_series["ID"]
	original_series_uid = original_series["MainDicomTags"]["SeriesInstanceUID"]
	original_study_count = len(get_studies(orthanc_api))

	modal = open_series_anonymization(
		page, original_study["ID"], original_series_id
	)
	anonymized_patient_id = modal.locator("#modify-input-PatientID").input_value()
	assert anonymized_patient_id
	assert anonymized_patient_id != "TEST_2"
	assert modal.locator("#modify-input-PatientName").input_value().startswith(
		"Anonymized "
	)
	modal.locator("#modify-footer-button-modify").click()
	expect(modal.locator(".progress-bar.bg-success")).to_have_attribute(
		"style", "width: 100%;", timeout=30000
	)

	studies = get_studies(orthanc_api)
	assert len(studies) == original_study_count + 1
	retained_study = get_study_for_patient(studies, "TEST_2")
	retained_series = get_series(orthanc_api, retained_study["ID"])
	assert any(series["ID"] == original_series_id for series in retained_series)
	assert any(
		series["MainDicomTags"]["SeriesInstanceUID"] == original_series_uid
		for series in retained_series
	)

	anonymized_study = next(
		study for study in studies
		if study["PatientMainDicomTags"]["PatientName"].startswith("Anonymized ")
	)
	assert anonymized_study["PatientMainDicomTags"]["PatientID"] == anonymized_patient_id
	anonymized_series = get_series_for_study(orthanc_api, anonymized_study["ID"])
	assert anonymized_series["ID"] != original_series_id
	assert anonymized_series["MainDicomTags"]["Modality"] == "CR"
