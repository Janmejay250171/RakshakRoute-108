/**
 * Google Apps Script to auto-generate the reusable RakshakRoute-108 NH-55 Hospital Call Log Form.
 * A single Google account can submit this form repeatedly for every hospital call.
 *
 * How to use (30 seconds):
 * 1. Go to https://script.google.com and click "New project".
 * 2. Delete placeholder code and paste this entire file.
 * 3. Click Save, select "createHospitalCallForm", and click Run (grant Forms permission once).
 * 4. Open Execution Log to copy the Shareable Form URL and Responses Sheet link.
 */

function createHospitalCallForm() {
  var form = FormApp.create('RakshakRoute-108 | NH-55 Hospital Call Log');
  form.setDescription(
    'Quick log for each hospital call on NH-55 (Cuttack - Dhenkanal - Angul - Talcher).\n' +
    'Submit once per call. After submitting, click "Submit another response" for the next hospital.'
  );
  form.setLimitOneResponsePerUser(false);
  form.setShowLinkToRespondAgain(true);
  form.setProgressBar(false);
  form.setConfirmationMessage('Logged! Tap "Submit another response" to log your next hospital call.');

  // 1. Hospital Name (Priority-8 first)
  form.addListItem()
    .setTitle('1. Hospital Name')
    .setChoiceValues([
      '[PRIORITY] District Headquarters Hospital Dhenkanal',
      '[PRIORITY] District Headquarters Hospital Angul',
      '[PRIORITY] Pabitra Mohan Pradhan Medical College & Hospital (PMPMCH), Talcher',
      '[PRIORITY] SCB Medical College & Hospital, Cuttack',
      '[PRIORITY] Surendra Hospital (Banarpal/Angul)',
      '[PRIORITY] Samal Care Pvt. Ltd., Angul',
      '[PRIORITY] Community Health Centre Banarpal',
      '[PRIORITY] Sub-Divisional Hospital Hindol',
      'Arogya Nursing Home, Dhenkanal',
      'Ashwini Hospital & Trauma Centre, Cuttack',
      'City Hospital / DHH Cuttack',
      'Community Health Centre Chhendipada',
      'Community Health Centre Odapada',
      'Community Health Centre Tangi',
      'Debi Durga Hospital, Dhenkanal',
      'Disha Hospital, Dhenkanal',
      'Kalinga Eye Hospital & Research Centre, Dhenkanal',
      'Kalyani Multi Speciality Hospital, Angul',
      'Krish Hospital, Angul',
      'Krishna Clinic & Nursing Home, Angul',
      'Lions Bhoomika Eye Hospital, Angul',
      'Panda Nursing Home, Dhenkanal',
      'Sarojini Health Care, Angul',
      'Shree Jagannath Hospital, Dhenkanal',
      'Sub-Divisional Hospital Athagarh',
      'Sub-Divisional Hospital Kamakhyanagar',
      'Sub-Divisional Hospital Talcher',
      'Sun Hospital Pvt. Ltd., Cuttack'
    ])
    .setRequired(true);

  // 2. Call Time
  form.addMultipleChoiceItem()
    .setTitle('2. Call Time')
    .setChoiceValues([
      'Daytime (11 AM - 4 PM)',
      'Late Night (11 PM - 2 AM)'
    ])
    .setRequired(true);

  // 3. Call Outcome (Green / Yellow / Red)
  form.addMultipleChoiceItem()
    .setTitle('3. Call Outcome')
    .setChoiceValues([
      'Answered (Full)',
      'Partial / Receptionist did not know all',
      'Did not take the call / Refused'
    ])
    .setRequired(true);

  // 4. Who Answered / Line Type
  form.addMultipleChoiceItem()
    .setTitle('4. Who Answered?')
    .setChoiceValues([
      '24x7 Casualty / ER Desk',
      'Hospital Reception',
      'Admin Office Only',
      'Doctor / Nurse on Duty',
      'Nobody / Switched Off / Invalid'
    ])
    .setRequired(false);

  // 5. Direct 24x7 Casualty Number
  form.addTextItem()
    .setTitle('5. Direct 24x7 Casualty / Emergency Number (if they gave one)')
    .setRequired(false);

  // 6. CT Scan at Night
  form.addMultipleChoiceItem()
    .setTitle('6. CT Scan Availability (Night / 2 AM)')
    .setChoiceValues([
      'Available 24x7 Onsite',
      'On-Call (technician comes from outside)',
      'Not Available',
      'Did not know'
    ])
    .setRequired(false);

  // 7. On-call ETA
  form.addTextItem()
    .setTitle('7. If On-Call, how many minutes for CT technician to arrive? (e.g. 30)')
    .setRequired(false);

  // 8. Surgeon at Night
  form.addMultipleChoiceItem()
    .setTitle('8. Surgeon / Trauma Doctor at Night (2 AM)')
    .setChoiceValues([
      'Available 24x7 Onsite',
      'On-Call',
      'Not Available',
      'Did not know'
    ])
    .setRequired(false);

  // 9. Blood Storage
  form.addMultipleChoiceItem()
    .setTitle('9. Blood Storage / Blood Bank Available?')
    .setChoiceValues([
      'Available',
      'Not Available',
      'Did not know'
    ])
    .setRequired(false);

  // 10. Ventilator ICU
  form.addMultipleChoiceItem()
    .setTitle('10. Ventilator / ICU Bed Available?')
    .setChoiceValues([
      'Available',
      'Not Available',
      'Did not know'
    ])
    .setRequired(false);

  // 11. 108 PM-JAY Acceptance
  form.addMultipleChoiceItem()
    .setTitle('11. Accepts 108 Road Accident / PM-JAY Patients?')
    .setChoiceValues([
      'Yes',
      'No',
      'Did not know'
    ])
    .setRequired(false);

  // 12. Notes
  form.addTextItem()
    .setTitle('12. Short Note (optional, e.g. "Admin line only, night number unreachable")')
    .setRequired(false);

  Logger.log('====================================================');
  Logger.log('FORM CREATED SUCCESSFULLY!');
  Logger.log('Edit URL (for you): ' + form.getEditUrl());
  Logger.log('Shareable Link (send to Friend 1): ' + form.getPublishedUrl());
  Logger.log('====================================================');
}
