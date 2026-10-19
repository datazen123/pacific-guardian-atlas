# Field note — health-vulnerable people in evacuation

**Date:** 2026-10-19 (ET)
**Source:** quick conversation with a cardiovascular-MRI professional who works in technical sales in Asia, between the software engineers who build the imaging systems and the doctors and practitioners who use them.

## Question asked

When a risk area is evacuated, people with high-risk health conditions can slow the evacuation down, or at least make up a large part of risk management before, during and after a natural disaster. How do we maximize safety for them?

## What they said

- **Focal point:** the local government's electronic health record (EHR), where one exists in the country.
- **Pilot order:** most countries prioritize patient safety, so pilot in more developed countries first and let less developed countries follow.
- **Precondition:** a better digital-health ecosystem, with consolidated electronic health records.
- **Main obstacle:** health data sits in silos today.

## Owner's initial thoughts

- Keep the time and attention asked of the people who maintain health records close to zero.
- Wherever a person goes, including into a disaster risk area, a prevention system should help cut the risk and delay of getting them ready to move. Example: someone with a high-risk cardiovascular condition, or an illness that affects their vitals.
- Question to answer: what systems, practices and procedures can be set up for them, and how are they refined over time?

## What this means for the Atlas

- Add a **health-vulnerability layer** next to buildings, roads and lifelines: who needs powered equipment, dialysis, oxygen, mobility help or an ICU transfer, and where they are.
- Keep it **consent-based and aggregated**. The Atlas should consume counts or flags per area from the EHR owner (government or hospital), never raw records. The zero-trust safety layer already blocks the LLM from making decisions; health data needs the same treatment plus privacy law (Japan APPI, Taiwan PDPA, HIPAA-like rules elsewhere).
- **Pilot in Japan** (existing My Number health-insurance card link and municipal "evacuation support needed" registries, 避難行動要支援者名簿), then a second developed system such as Taiwan's NHI MediCloud, before lower-resource countries.
- Fits the existing Noto replay: incident 5 (hospital power out, evacuate ICU patients) is the first test case.

## Open questions

- Who owns the data feed in each pilot country, and what is the legal basis for sharing it in an emergency?
- Which conditions matter most for evacuation timing, and who decides the list (clinicians, not engineers)?
- Can this work offline on the local consensus nodes when the central link is down?
