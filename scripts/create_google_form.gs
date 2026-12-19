/**
 * Google Apps Script to auto-generate the RakshakRoute-108 1-Page Clinical Check Form.
 *
 * How to use (takes 30 seconds):
 * 1. Go to https://script.google.com and click "New project".
 * 2. Delete any placeholder code and paste this entire file.
 * 3. Press Ctrl+S (Save), select "createRakshakRouteDoctorForm", and click Run.
 * 4. Copy the Shareable Link from the Execution Log at the bottom.
 */

function createRakshakRouteDoctorForm() {
  var form = FormApp.create('RakshakRoute-108 — 2-Minute Clinical Check');
  form.setDescription(
    'We are building RakshakRoute-108, a 2:00 AM hospital selection guide for 108 ambulances on rural highways (NH-55, Odisha) for the IIT Madras Road Safety Hackathon.\n\n' +
    'Why: Odisha\'s 108 rule allows taking crash victims to private PM-JAY clinics, but 108 cannot transfer the patient out afterward if stabilization fails. Please tap your answers below (1 page, ~2 minutes).'
  );
  form.setConfirmationMessage(
    'Thank you! Your clinical feedback will directly shape RakshakRoute-108 and will be credited in our documentation.'
  );

  form.addTextItem()
    .setTitle('Your Name, Role & Hospital / 108 Unit')
    .setHelpText('Example: Dr. A. Mohanty, Casualty MO, DHH Angul (or EMT, 108 Unit Cuttack)')
    .setRequired(true);

  form.addMultipleChoiceItem()
    .setTitle('May we credit your review in our project documentation?')
    .setChoiceValues([
      'Yes, credit my name and role',
      'Credit my role and hospital type only (keep name private)'
    ])
    .setRequired(true);

  form.addMultipleChoiceItem()
    .setTitle('1. Breathing / Airway Emergency Rule')
    .setHelpText(
      'If a crash victim has blocked breathing (unstable airway) or is about to collapse, do you agree with routing ONLY to the nearest Government Hospital first for breathing stabilization (avoiding private clinics locked by the 108 transfer ban) — unless a verified 24-hour Trauma Center is within 12 minutes?'
    )
    .setChoiceValues([
      'Yes — Government hospital stabilization first unless Trauma Center <= 12 min',
      'Mostly yes — increase direct Trauma Center cutoff to 15–20 min',
      'No — explain briefly in Question 4'
    ])
    .setRequired(true);

  form.addMultipleChoiceItem()
    .setTitle('2A. Severe Head Injury Drive Limit (Breathing normal, unconscious/confused)')
    .setHelpText(
      'To skip a clinic with no night CT scan and drive straight to a 24-hour Trauma Center, we set max drive limits of 30 minutes (Basic Ambulance) and 60 minutes (ICU/Advanced Ambulance). Are these safe?'
    )
    .setChoiceValues([
      'Yes — 30 min (Basic) and 60 min (ICU/Advanced) are safe',
      'Too long — reduce limits (write suggested minutes below)',
      'Could be longer if the closer clinic has no CT scan',
      'Depends on patient vitals'
    ])
    .setRequired(true);

  form.addMultipleChoiceItem()
    .setTitle('2B. Heavy Bleeding / Shock Drive Limit (Low blood pressure, breathing normal)')
    .setHelpText(
      'Because a Basic Ambulance cannot give blood or advanced IV pressure support, we set tighter limits of 15 minutes (Basic Ambulance) and 30 minutes (ICU/Advanced Ambulance). Are these safe?'
    )
    .setChoiceValues([
      'Yes — 15 min (Basic) and 30 min (ICU/Advanced) are safe',
      'Too long — Basic Ambulance should stop if > 10 min',
      'Needs adjustment (write suggested minutes below)'
    ])
    .setRequired(true);

  form.addTextItem()
    .setTitle('Optional: Suggested Drive Limits (Minutes)')
    .setHelpText('Fill only if you suggest different minutes for Q2A or Q2B.')
    .setRequired(false);

  form.addCheckboxItem()
    .setTitle('3. Anything Missing in Our 2:00 AM Trauma Readiness Check?')
    .setHelpText(
      'Currently we check: (a) CT scan tech onsite or confirmed on-call arrival time, (b) Surgeon onsite or on-call, and (c) Overnight blood storage (for heavy bleeding).'
    )
    .setChoiceValues([
      'Anesthetist availability overnight',
      'Functional ICU ventilator bed',
      'Orthopedic / Neurosurgeon cover',
      'Nothing missing — current 3 checks are enough'
    ])
    .showOtherOption(true);

  form.addParagraphTextItem()
    .setTitle('4. One Real-World Exception or Safety Tweak')
    .setHelpText('Any situation where skipping a closer clinic could still be risky, or one rule change you recommend?')
    .setRequired(false);

  Logger.log('Edit URL: ' + form.getEditUrl());
  Logger.log('Shareable Link (send to doctors): ' + form.getPublishedUrl());
}
