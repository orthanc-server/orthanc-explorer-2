from playwright.sync_api import sync_playwright, Page, expect
import pathlib
import time
import json
import requests

here = pathlib.Path(__file__).parent.resolve()


class TestContext:
    __test__ = False
    _level = 0

    def __init__(self, title):
        self.title = title

    def __enter__(self):
        print("  " * TestContext._level *2 + f">>> {self.title}")
        TestContext._level += 1
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        TestContext._level -= 1

        status = "OK" if exc_type is None else "FAILED"

        print(
            "  " * TestContext._level * 2
            + f"<<< {self.title} [{status}]"
        )

        return False

def get_collapsed_studies(page: Page):
    return page.locator(".study-row-collapsed")

def get_expanded_studies(page: Page):
    return page.locator(".study-row-expanded")

def get_mobile_study_cards(page: Page):
    return page.locator(".mobile-resource-card")

def expand_first_mobile_study_card(page: Page):
    page.locator(".mobile-resource-card .resource-card").first.click()

def get_date_picker(page: Page, id: str):
    return page.locator(f"{id} input").first

def login_keycloak(page: Page, username: str, pwd:str):
    expect_login_screen_displayed(page)
    page.locator("#username").fill(username)
    page.locator("#password").fill(pwd)
    page.locator("#kc-login").click()

def expect_login_screen_displayed(page: Page):
    expect(page.locator("#username")).to_be_visible()
    expect(page.locator("#password")).to_be_visible()
    expect(page.locator("#kc-login")).to_be_visible()

def upload_file(page: Page, file_path):
    page.locator("#filesUpload").set_input_files(file_path)

def take_screenshot(page: Page, name):
    page.screenshot(path=here / f"screenshots/{name}.png", full_page=True)

def get_first_email_for(recipient: str, timeout=10):
    deadline = time.time() + timeout

    while time.time() < deadline:
        try:
            response = requests.get("http://localhost:1080/email")
            emails = response.json()
            for email in emails:
                if recipient in email.get("to", "")[0]['address']:
                    return email
        except Exception as ex:
            pass
        time.sleep(0.2)

    raise AssertionError(
        f"No email received for {recipient} within {timeout}s"
    )

def wait_study_list_visible(page: Page):
    expect(page.locator("#desktop-filter-PatientName, #mobile-filter-PatientName")).to_be_visible(timeout=5000)

def fill_filter(page: Page, filter: str, text: str):
    page.locator(f"#desktop-filter-{filter}, #mobile-filter-{filter}").fill(text)

def expect_filter_to_have_value(page: Page, filter: str, expectedTextOrRegex):
    expect(page.locator(f"#desktop-filter-{filter}, #mobile-filter-{filter}")).to_have_value(expectedTextOrRegex)

def expected_date_picker_to_have_value(page: Page, filter: str, expectedTextOrRegex):
    expect(page.locator(f"#dp-input-desktop-{filter}, #dp-input-mobile-{filter}")).to_have_value(expectedTextOrRegex)

def wait_for_job_completion(page: Page):
    expect(page.locator(".progress-bar.bg-success")).to_have_attribute(
        "style", "width: 100%;", timeout=5000
    )

def expand_first_study(page: Page):
    page.locator("tr.study-row-collapsed").first.click()

def get_texts_from_first_collapsed_study(page: Page):
    return page.locator("tr.study-row-collapsed").first.locator("td").all_text_contents()

def get_texts_from_first_collapsed_study(page: Page):
    return page.locator("tr.study-row-expanded").first.locator("td").all_text_contents()

def fill_tag(page: Page, tag: str, value: str):
    tag_row = page.locator(".row").filter(has_text=tag).first
    tag_input = tag_row.locator("input").first
    tag_input.fill(value)
    if "date" in tag.lower():
        tag_input.press("Enter")

def open_study(page: Page, study_id: str):
    study_details = page.locator(f"#study-details-{study_id}")
    if not study_details.is_visible():
        page.goto("/ui/app/")
        study_row = page.locator(f'td[data-bs-target="#study-details-{study_id}"]').first
        expect(study_row).to_be_visible(timeout=2000)
        study_row.click()
        expect(study_details).to_be_visible(timeout=2000)

def open_series(page: Page, study_id: str, series_id: str):
    series_details = page.locator(f"#series-details-{series_id}")
    if not series_details.is_visible():
        open_study(page, study_id)
        series_row = page.locator(f'td[data-bs-target="#series-details-{series_id}"]').first
        expect(series_row).to_be_visible(timeout=2000)
        series_row.click()
        expect(series_details).to_be_visible(timeout=2000)

def modify_study(
        page: Page,
        study_id: str,
        modify_tags: dict,
        insert_tags: dict = None,
        remove_tags: list = None,
        action: str = "Modify Study tags",
        mode: str = "modifyDuplicate"
    ):
    assert action in ["Modify Study tags", "Change patient", "Modify Patient tags"], f"Invalid action: {action}"
    assert mode in ["modifyDuplicate", "modifyNewUids", "modifyKeepUids"], f"Invalid mode: {mode}"

    open_study(page, study_id)
    modify_button = page.locator(f'button[data-bs-target="#modify-modal-{study_id}"]')
    expect(modify_button).to_be_visible(timeout=2000)
    modify_button.click()
    page.get_by_role("button", name=action, exact=True).click()

    for tag, value in modify_tags.items():
        fill_tag(page, tag, value)

    if insert_tags:
        for tag, value in insert_tags.items():
            page.locator("#dropdownInsertTag").click()
            page.get_by_text(tag, exact=True).click()
            fill_tag(page, tag, value)

    if remove_tags:
        for tag in remove_tags:
            tag_row = page.locator(".row").filter(has_text=tag).first
            tag_row.locator("button[title='Remove tag']").click()
            expect(tag_row.locator("button[title='Undo remove tag']")).to_be_visible()

    page.locator(f"#{mode}").click()
    page.locator("#modify-footer-button-modify").click()
    if action == "Change patient":
        select_button = page.get_by_role("button", name="Select", exact=True)
        expect(select_button).to_be_visible(timeout=2000)
        select_button.click()
    wait_for_job_completion(page)

def modify_series(
        page: Page,
        study_id: str,
        series_id: str,
        modify_tags: dict = None,
        action: str = "Modify series tags",
        mode: str = "modifyDuplicate",
    ):
    assert action in ["Change study", "Create new study", "Modify series tags"], f"Invalid action: {action}"
    assert mode in ["modifyDuplicate", "modifyNewUids", "modifyKeepUids"], f"Invalid mode: {mode}"

    open_series(page, study_id, series_id)
    modify_button = page.locator(f'button[data-bs-target="#modify-modal-{series_id}"]')
    expect(modify_button).to_be_visible(timeout=2000)
    modify_button.click()
    page.get_by_role("button", name=action, exact=True).click()

    for tag, value in (modify_tags or {}).items():
        fill_tag(page, tag, value)

    if action == "Modify series tags":
        page.locator(f"#{mode}").click()

    page.locator("#modify-footer-button-modify").click()
    if action == "Create new study":
        select_button = page.get_by_role("button", name="Select", exact=True)
        try:
            select_button.wait_for(state="visible", timeout=2000)
            select_button.click()
        except:
            # No existing patient. The new study will be created for a new patient.
            pass
    wait_for_job_completion(page)

def anonymize_study(
        page: Page,
        study_id: str,
        anonymize_tags: dict
    ):
    open_study(page, study_id)
    anonymize_button = page.locator(f'button[data-bs-target="#anonymize-modal-{study_id}"]')
    expect(anonymize_button).to_be_visible(timeout=2000)
    anonymize_button.click()

    anonymized_patient_id = page.locator("#modify-input-PatientID").input_value()
    anonymized_patient_name = page.locator("#modify-input-PatientName").input_value()
    assert anonymized_patient_id
    assert anonymized_patient_name.startswith("Anonymized")

    for tag, value in anonymize_tags.items():
        fill_tag(page, tag, value)

    page.get_by_role("button", name="Anonymize", exact=True).click()
    wait_for_job_completion(page)
    return anonymized_patient_id

def anonymize_series(
        page: Page,
        study_id: str,
        series_id: str
    ):
    open_series(page, study_id, series_id)
    anonymize_button = page.locator(f'button[data-bs-target="#anonymize-modal-{study_id}"]')
    expect(anonymize_button).to_be_visible(timeout=2000)
    anonymize_button.click()

    anonymized_patient_id = page.locator("#modify-input-PatientID").input_value()
    anonymized_patient_name = page.locator("#modify-input-PatientName").input_value()
    assert anonymized_patient_id
    assert anonymized_patient_name.startswith("Anonymized")

    page.get_by_role("button", name="Anonymize", exact=True).click()
    wait_for_job_completion(page)
    return anonymized_patient_id
