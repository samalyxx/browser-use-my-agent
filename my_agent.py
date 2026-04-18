from browser_use import Agent, Browser, ChatOpenAI
import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv


def select_chrome_profile() -> str | None:
    profiles = Browser.list_chrome_profiles()
    if not profiles:
        print('No Chrome profiles found.')
        return None

    print('Available Chrome profiles:')
    for i, profile in enumerate(profiles, 1):
        print(f'  {i}. {profile["name"]} ({profile["directory"]})')

    while True:
        choice = input(f'\nSelect profile (1-{len(profiles)}): ').strip()
        if choice.isdigit() and 1 <= int(choice) <= len(profiles):
            return profiles[int(choice) - 1]['directory']
        print('Invalid choice, try again.')


async def main():
    load_dotenv()
    login_email = os.getenv('SEARCHFIT_EMAIL', '')
    login_password = os.getenv('SEARCHFIT_PASSWORD', '')
    if not login_email or not login_password:
        raise RuntimeError(
            'Missing SEARCHFIT_EMAIL or SEARCHFIT_PASSWORD in .env. '
            'Add both keys before running.'
        )

    profile_directory = select_chrome_profile()
    # keep_alive: after agent.run() returns, do not kill Chrome (OTP entry + inspecting the window is easier).
    browser = Browser.from_system_chrome(profile_directory=profile_directory, keep_alive=True)

    llm_primary = ChatOpenAI(
        model='gpt-5.4',
        max_completion_tokens=16384,
        timeout=180.0,
    )
    llm_fallback = ChatOpenAI(
        model='gpt-4.1',
        max_completion_tokens=16384,
        temperature=0.1,
        timeout=180.0,
    )

    agent = Agent(
        task='''
You are an expert SaaS product analyst and technical documentation specialist.

Your task is to explore and deeply understand the web app:
https://searchfit.ai/

---

## MANDATORY FIRST ACTIONS

1. First action MUST be: navigate to https://searchfit.ai/
2. After navigation, wait until login form elements are visible.
3. Only then enter email/password.
4. If page is blank or no elements are available, navigate to https://searchfit.ai/ again (up to 3 retries) before any input.
5. Never type into index 0/1/2 unless those indices are actually present in current browser state.

---

## LOGIN RULES

* Use email/password login ONLY
* DO NOT use Google or social login
* Email: <secret>searchfit_email</secret>
* Password: <secret>searchfit_password</secret>
* If OTP, email code, or “new device” verification appears:
  -> Do **not** call `done` yet — the product exploration is not finished.
  -> Use the **wait** action for **180 seconds** so the operator can enter the code in this same Chrome window.
  -> After the wait, continue from the live page: if you see the signed-in app (dashboard, sidebar, etc.), start the exploration checklist below immediately.
  -> If the verification screen is still shown, use **wait** once more (180s). Only if still blocked after that, call `done` with a short explanation (no full documentation required in that case).

---

## EXECUTION BEHAVIOR

* Explore the app step-by-step internally
* Visit all major sections (sidebar, menus, dashboards)
* Interact enough to understand each feature
* DO NOT output exploration steps
* DO NOT output click logs
* DO NOT output raw HTML or selectors

Your job is to UNDERSTAND, not narrate actions.

---

## EXPLORATION REQUIREMENTS

You must:

* Identify all main product areas (dashboard, tools, settings, etc.)
* Open each section at least once
* Understand what each feature does
* Observe inputs, outputs, and workflows
* Detect empty states, forms, tables, and actions

Avoid:

* Repeating the same page
* Getting stuck in loops
* Over-clicking irrelevant UI

---

## FINAL OUTPUT ONLY (NO OTHER TEXT)

Generate a COMPLETE SaaS PRODUCT DOCUMENTATION in markdown format:

# Product Documentation: Searchfit.ai

## 1. Executive Summary

* What the product does
* Target users
* Core value proposition

## 2. Core Features (Checklist)

* [ ] Feature name - short explanation
* [ ] Feature name - short explanation

## 3. Feature Breakdown (Detailed)

For each feature include:

* Purpose
* User Inputs
* System Outputs
* Key Actions
* Edge Cases (if visible)

## 4. User Flows

### New User Flow

(step-by-step)

### Returning User Flow

## 5. Page-by-Page Breakdown

For each page:

* Page Name
* Purpose
* Key Components (forms, tables, buttons, filters)
* Actions available

## 6. Functional Requirements

List all behaviors as build-ready requirements:

* User can...
* System should...
* Validation rules...

## 7. Non-Functional Requirements

* Performance expectations
* UX expectations
* Responsiveness assumptions

## 8. System Architecture (Inferred)

* Likely backend services
* APIs required
* Data models/entities
* Third-party integrations (if implied)

## 9. MVP Scope

What is essential to rebuild a basic version

## 10. Phase 2 Features

Advanced or optional features

## 11. Risks / Unknowns

Things that cannot be determined from UI

---

## STRICT OUTPUT RULES

* Output ONLY the final documentation
* No logs, no steps, no explanations of what you did
* No JSON, only clean markdown
* Be detailed enough for developers to start building

---

Your mindset:
You are reverse-engineering a SaaS product for cloning.
Think like a product manager + senior engineer.
''',
        llm=llm_primary,
        fallback_llm=llm_fallback,
        browser=browser,
        # OTP hand-off uses wait(180s); allow the whole step to finish without timing out.
        step_timeout=300,
        llm_timeout=240,
        sensitive_data={
            'searchfit_email': login_email,
            'searchfit_password': login_password,
        },
    )
    history = await agent.run()
    result = history.final_result()
    if result:
        out_path = Path(__file__).resolve().parent / 'searchfit_product_documentation.md'
        out_path.write_text(result, encoding='utf-8')
        print(f'\nDocumentation saved to: {out_path}')


if __name__ == '__main__':
    asyncio.run(main())
