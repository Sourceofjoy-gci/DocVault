# e-Estate File Cover Digitisation Interface Specification  
## Master of the High Court – Estate File Cover Capture

**Document purpose:**  
This markdown specification extracts the content appearing on the provided Master of the High Court estate file cover images and converts it into a structured interface design guide for digitising hard-copy estate files into soft-copy records.

**Important scope note:**  
This specification is **not** for automating estate administration business processes. It is only for creating a digital soft copy of the existing hard-copy file cover and related file registers. The system should capture, preserve, index, and retrieve the information exactly as it appears on the physical file cover.

---

# 1. Source Material Reviewed

The provided images show three parts of the physical estate file cover:

1. **Main Estate File Cover / Control Sheet**  
   Contains estate identification details, Master’s number, executor information, preliminary documents, letters of administration, and accounts checklist.

2. **Beneficiary Balance / Beneficiary Register Sheet**  
   Contains a table for recording beneficiaries and related book, folio, and balance information.

3. **Document Index / Folio Register Sheet**  
   Contains a table for listing documents filed in the estate file, with folio number, document description, signature, and date.

---

# 2. Extracted Content from the File Cover Images

## 2.1 Main Estate File Cover

The main file cover contains the following heading and fields:

```text
Eswatini Government Master Of The High Court
EH
Estate File No:
Estate of the Late:
Master's number E/:
Officer acting as Master:
Name of Executor/s:
Attorney/s/Bank:
```

---

## 2.2 Section 1: Preliminary

The file cover contains a **PRELIMINARY** section with the following entries:

```text
1. PRELIMINARY

1. Death Notice received on: ______________________________ (2 copies) [.25c]

2. Will (original / certified copy) received on: ____________ (2/3 copies) [E1.00]

3. Inventory received on: _________________________________ (2 copies) [.50c]

4. Death Certificate (Where death outside Eswatini) received on: ______________
```

---

## 2.3 Section 2: Letters of Administration

The file cover contains a **LETTERS OF ADMINISTRATION** section with the following entries:

```text
2. LETTERS OF ADMINISTRATION

1. (DATIVE) MEETING Advertised: __________________________ held: __________________ (3.00)

2. Security granted on: __________________________ for E __________________ OR

   (RESEAL) advert (Sec. 36) (40 on: ______________________ expires: ______________________

3. LETTERS of Administration Testamentary/Dative/Reseal issued on: __________________ (# 2.00)
```

> Note: The text on the image is faint in parts. The interface should preserve these labels as captured above, while allowing the Judiciary to adjust the exact statutory fee labels or wording during validation.

---

## 2.4 Section 3: Accounts

The file cover contains an **ACCOUNTS** section with the following entries:

```text
3. ACCOUNTS

1. First Liquidation and Distribution account due: __________________ received: __________________
   Approved: __________________

2. Executor's Inventory (50c) received: __________________

3. Second account required Yes/No due: __________________ received: __________________

4. Master's Fees (E) Demanded: __________________ paid: __________________ G.R. __________________

5. E.D. (E ______________) Demanded: __________________ paid: __________________ G.R. __________________

   S.D. (E ______________) Demanded: __________________ paid: __________________ G.R. __________________

6. Acquittances demanded: __________________ received: __________________

7. Power of Attorney endorsed for Transfer: __________________

8. Proof of Transfer received: __________________

9. Filed: __________________
```

---

## 2.5 Beneficiary Balance / Beneficiary Register Sheet

The beneficiary sheet contains the following header fields:

```text
ESTATE LATE: ______________________________

FILE NUMBER: ______________________________
```

The sheet also contains a table with the following columns:

```text
DATE | NAME OF BENEFICIARY | BOOK NO. | FOLIO NO. | BALANCE TO DATE
```

This table appears to allow multiple beneficiary entries.

---

## 2.6 Document Index / Folio Register Sheet

The document index sheet contains a table with the following columns:

```text
FOLIO NO. | DESCRIPTION OF DOCUMENT | SIGNATURE & DATE
```

This table appears to allow multiple document index entries.

---

# 3. Digitisation Objective

The digital interface must reproduce the hard-copy file cover in electronic form. Its purpose is to:

- capture the same information appearing on the physical file cover;
- preserve the structure of the original file;
- allow scanned documents to be linked to the file;
- create a searchable electronic file cover;
- allow users to retrieve a soft copy of the physical file;
- maintain a digital document index and beneficiary register;
- support quality control during digitisation;
- avoid introducing new business workflow rules at this stage.

The interface must be designed as a **digital representation of the physical file**, not as a full estate administration case-management workflow.

---

# 4. Recommended Interface Structure

The interface should be divided into the following screens or tabs:

1. **File Identification**
2. **Preliminary Documents**
3. **Letters of Administration**
4. **Accounts**
5. **Beneficiary Register**
6. **Document Index / Folio Register**
7. **Scanned File Attachments**
8. **Digitisation Metadata and Quality Check**

---

# 5. Screen 1: File Identification

## 5.1 Purpose

This screen captures the basic identification information appearing at the top of the file cover.

## 5.2 Fields to Capture

| Field Label | Input Type | Required | Notes |
|---|---|---:|---|
| Estate File No. | Text | Yes | Capture exactly as written on the file cover. |
| Estate of the Late | Text | Yes | Full name of the deceased person as written on the file. |
| Master’s Number | Text | Yes | Format may include “E/…” or other existing manual numbering. |
| Officer Acting as Master | Text | No | Name or designation as written on file. |
| Name of Executor/s | Text / Repeatable | No | Allow multiple executors where applicable. |
| Attorney/s / Bank | Text / Repeatable | No | Capture law firm, attorney, bank, or institution recorded. |
| Cover Type / Prefix | Text | No | Example: “EH” as shown on the file cover. |
| Region / Office | Dropdown | No | Optional digitisation metadata, e.g. Mbabane, Manzini, Nhlangano, Siteki. |
| Physical File Location | Text | No | Shelf, registry, box, or archive location. |
| Digitised File Reference | Auto-generated / Text | Yes | Internal soft-copy reference. |

## 5.3 Interface Notes

The layout should visually resemble the physical cover by placing estate identification fields at the top. This will help data capturers compare the hard copy with the electronic interface.

---

# 6. Screen 2: Preliminary Documents

## 6.1 Purpose

This screen captures whether preliminary estate documents were received and the dates recorded on the file cover.

## 6.2 Fields to Capture

| No. | Field Label | Input Type | Required | Notes |
|---:|---|---|---:|---|
| 1 | Death Notice Received On | Date | No | Capture date from file cover. |
| 2 | Death Notice Copies | Number | No | Default/guide: 2 copies. |
| 3 | Death Notice Fee / Stamp Value | Currency/Text | No | Image shows “.25c”. |
| 4 | Will Type | Dropdown | No | Options: Original, Certified Copy, Not Applicable, Unknown. |
| 5 | Will Received On | Date | No | Capture date from file cover. |
| 6 | Will Copies | Text/Number | No | Image indicates 2/3 copies. |
| 7 | Will Fee / Stamp Value | Currency/Text | No | Image indicates E1.00. |
| 8 | Inventory Received On | Date | No | Capture date from file cover. |
| 9 | Inventory Copies | Number | No | Image indicates 2 copies. |
| 10 | Inventory Fee / Stamp Value | Currency/Text | No | Image indicates .50c. |
| 11 | Death Certificate Where Death Outside Eswatini Received On | Date | No | Use only where applicable. |
| 12 | Preliminary Remarks | Long Text | No | For unclear handwriting, missing entries, or digitisation comments. |

## 6.3 Suggested Interface Design

Use a checklist layout:

- Document name
- Received date
- Number of copies
- Fee/stamp value
- Scanned document link
- Remarks

---

# 7. Screen 3: Letters of Administration

## 7.1 Purpose

This screen captures the entries related to Dative Meeting, security, reseal advert, and issuing of Letters of Administration.

## 7.2 Fields to Capture

| No. | Field Label | Input Type | Required | Notes |
|---:|---|---|---:|---|
| 1 | Dative Meeting Advertised On | Date | No | From “(DATIVE) MEETING Advertised”. |
| 2 | Dative Meeting Held On | Date | No | From “held”. |
| 3 | Dative Meeting Fee / Stamp Value | Currency/Text | No | Image indicates “3.00”. |
| 4 | Security Granted On | Date | No | Capture date. |
| 5 | Security Amount | Currency | No | “for E …”. |
| 6 | Security Remarks | Long Text | No | Any notes from file. |
| 7 | Reseal Advert Date | Date | No | From “(RESEAL) advert”. |
| 8 | Reseal Section Reference | Text | No | Image appears to refer to Sec. 36 / 40. |
| 9 | Reseal Advert Expiry Date | Date | No | From “expires”. |
| 10 | Letters of Administration Type | Dropdown | No | Testamentary, Dative, Reseal, Unknown. |
| 11 | Letters of Administration Issued On | Date | No | Date issued. |
| 12 | Letters Issue Fee / Stamp Value | Currency/Text | No | Image indicates “# 2.00”. |
| 13 | Linked Scanned Letter | File Link | No | Link to scanned document if scanned. |
| 14 | Remarks | Long Text | No | For unclear or incomplete file cover entries. |

---

# 8. Screen 4: Accounts

## 8.1 Purpose

This screen captures the account-related checklist on the file cover.

## 8.2 Fields to Capture

| No. | Field Label | Input Type | Required | Notes |
|---:|---|---|---:|---|
| 1 | First Liquidation and Distribution Account Due Date | Date | No | From file cover. |
| 2 | First Liquidation and Distribution Account Received Date | Date | No | From file cover. |
| 3 | First Account Approved Date / Approval Note | Text/Date | No | The file cover has “Approved”. |
| 4 | Executor’s Inventory Received Date | Date | No | Image indicates “Executor’s Inventory (50c) received”. |
| 5 | Second Account Required | Dropdown | No | Yes, No, Unknown. |
| 6 | Second Account Due Date | Date | No | If applicable. |
| 7 | Second Account Received Date | Date | No | If applicable. |
| 8 | Master’s Fees Amount Demanded | Currency | No | “Master’s Fees (E) Demanded”. |
| 9 | Master’s Fees Amount Paid | Currency | No | “paid”. |
| 10 | Master’s Fees G.R. Number | Text | No | Government receipt number. |
| 11 | E.D. Amount | Currency/Text | No | Capture amount in brackets if written. |
| 12 | E.D. Amount Demanded | Currency | No | Capture amount demanded. |
| 13 | E.D. Amount Paid | Currency | No | Capture amount paid. |
| 14 | E.D. G.R. Number | Text | No | Government receipt number. |
| 15 | S.D. Amount | Currency/Text | No | Capture amount in brackets if written. |
| 16 | S.D. Amount Demanded | Currency | No | Capture amount demanded. |
| 17 | S.D. Amount Paid | Currency | No | Capture amount paid. |
| 18 | S.D. G.R. Number | Text | No | Government receipt number. |
| 19 | Acquittances Demanded Date / Note | Text/Date | No | As written. |
| 20 | Acquittances Received Date / Note | Text/Date | No | As written. |
| 21 | Power of Attorney Endorsed for Transfer | Text/Date | No | Capture exact file entry. |
| 22 | Proof of Transfer Received | Text/Date | No | Capture exact file entry. |
| 23 | Filed Date / Filed Note | Text/Date | No | Capture final filed notation. |
| 24 | Accounts Remarks | Long Text | No | For unclear entries. |

---

# 9. Screen 5: Beneficiary Register

## 9.1 Purpose

This screen captures the beneficiary balance table from the file cover.

## 9.2 Header Fields

| Field Label | Input Type | Required | Notes |
|---|---|---:|---|
| Estate Late | Text | Yes | Name of deceased as repeated on beneficiary sheet. |
| File Number | Text | Yes | Estate file number. |

## 9.3 Repeatable Table Fields

| Column | Input Type | Required | Notes |
|---|---|---:|---|
| Date | Date | No | Date of entry. |
| Name of Beneficiary | Text | No | Name as written on file. |
| Book No. | Text | No | Book reference. |
| Folio No. | Text | No | Folio reference. |
| Balance to Date | Currency/Text | No | Capture exactly as written. |
| Row Remarks | Text | No | For unclear handwriting or annotations. |

## 9.4 Interface Notes

The beneficiary register must allow unlimited rows or at least enough rows to match the physical form. Each row should be separately saved and linked to the estate file.

---

# 10. Screen 6: Document Index / Folio Register

## 10.1 Purpose

This screen captures the document index table that appears on the physical file.

## 10.2 Repeatable Table Fields

| Column | Input Type | Required | Notes |
|---|---|---:|---|
| Folio No. | Text/Number | No | Folio number written on file. |
| Description of Document | Text | No | Name or description of document. |
| Signature & Date | Text | No | Capture both signature reference and date as written. |
| Linked Scanned Document | File Link | No | Link to scanned document image/PDF if available. |
| Document Category | Dropdown | No | Optional for search; not required on hard copy. |
| Remarks | Text | No | For unclear entries. |

## 10.3 Suggested Document Categories

Although the physical form only has “Description of Document”, the digital interface may optionally classify documents for easier retrieval:

- Death Notice
- Death Certificate
- Will
- Inventory
- Executor Document
- Letter of Administration
- Security Document
- Meeting Notice
- Liquidation and Distribution Account
- Receipt
- Government Receipt
- Power of Attorney
- Transfer Proof
- Beneficiary Document
- Bank Document
- Correspondence
- Other

The category field should be optional because the primary objective is to preserve the hard-copy file, not to introduce a new business workflow.

---

# 11. Screen 7: Scanned File Attachments

## 11.1 Purpose

This screen allows the digitisation team to attach scanned images or PDFs of the physical file cover and documents.

## 11.2 Fields to Capture

| Field Label | Input Type | Required | Notes |
|---|---|---:|---|
| Scan Type | Dropdown | Yes | File Cover, Document, Beneficiary Sheet, Folio Register, Other. |
| File Upload | File Upload | Yes | PDF, JPG, PNG, TIFF. |
| Original Page Number | Number | No | Physical page number if available. |
| Folio Number | Text | No | Link to folio register. |
| Document Description | Text | No | Description of uploaded document. |
| Scan Date | Date/Auto | Yes | Date scanned. |
| Scanned By | User/Auto | Yes | Captured from logged-in user. |
| Scan Quality | Dropdown | Yes | Clear, Fair, Poor, Re-scan Required. |
| Remarks | Long Text | No | Any scan or document notes. |

## 11.3 Recommended Upload Rules

- Allow PDF, TIFF, JPG, and PNG.
- Preserve original scans.
- Do not overwrite original files.
- Allow re-scans but keep version history.
- Show preview before saving.
- Attach every scanned file to an estate file number.
- Store the file cover images separately from supporting documents.

---

# 12. Screen 8: Digitisation Metadata and Quality Check

## 12.1 Purpose

This screen records information about who digitised the file, when it was digitised, and whether the digital copy matches the physical file.

## 12.2 Fields to Capture

| Field Label | Input Type | Required | Notes |
|---|---|---:|---|
| Digitised By | User/Auto | Yes | Officer who captured the file. |
| Digitisation Date | Date/Auto | Yes | Date of capture. |
| Verified By | User | No | Officer who checked the record. |
| Verification Date | Date | No | Date verified. |
| Physical File Seen | Yes/No | Yes | Confirms original was checked. |
| File Cover Captured | Yes/No | Yes | Confirms cover fields captured. |
| Beneficiary Register Captured | Yes/No/Not Applicable | Yes | Based on file. |
| Document Index Captured | Yes/No/Not Applicable | Yes | Based on file. |
| All Available Documents Scanned | Yes/No/Partially | Yes | Digitisation completeness. |
| Re-scan Required | Yes/No | Yes | Quality control flag. |
| Data Capture Status | Dropdown | Yes | Draft, Captured, Verified, Needs Correction. |
| Quality Control Remarks | Long Text | No | Any issues observed. |

---

# 13. Suggested Digital Interface Layout

## 13.1 Top Header

The top of the screen should show:

```text
Master of the High Court – Estate File Digitisation
Estate File No: [__________]       Master’s No: [__________]
Estate of the Late: [_______________________________________]
Digitisation Status: [Draft / Captured / Verified / Needs Correction]
```

## 13.2 Navigation Tabs

```text
[File Identification] [Preliminary] [Letters of Administration] [Accounts]
[Beneficiary Register] [Document Index] [Scanned Attachments] [Quality Check]
```

## 13.3 Save Options

Recommended buttons:

- Save Draft
- Save and Continue
- Mark Capture Complete
- Send for Verification
- Request Correction
- Mark Verified
- Download Digital File Cover
- View Scanned Cover

---

# 14. Recommended Data Model

## 14.1 Estate File Table

```text
estate_files
- id
- estate_file_no
- estate_of_late
- masters_number
- officer_acting_as_master
- cover_prefix
- attorneys_bank
- physical_file_location
- region_office
- digitised_file_reference
- digitisation_status
- created_by
- created_at
- updated_by
- updated_at
```

## 14.2 Executors Table

```text
estate_executors
- id
- estate_file_id
- executor_name
- executor_type
- contact_details
- remarks
```

## 14.3 Preliminary Documents Table

```text
estate_preliminary_documents
- id
- estate_file_id
- death_notice_received_on
- death_notice_copies
- death_notice_fee
- will_type
- will_received_on
- will_copies
- will_fee
- inventory_received_on
- inventory_copies
- inventory_fee
- external_death_certificate_received_on
- remarks
```

## 14.4 Letters of Administration Table

```text
estate_letters_administration
- id
- estate_file_id
- dative_meeting_advertised_on
- dative_meeting_held_on
- dative_meeting_fee
- security_granted_on
- security_amount
- reseal_advert_date
- reseal_section_reference
- reseal_expiry_date
- letters_type
- letters_issued_on
- letters_issue_fee
- remarks
```

## 14.5 Accounts Table

```text
estate_accounts
- id
- estate_file_id
- first_ld_account_due_date
- first_ld_account_received_date
- first_ld_account_approved_note
- executors_inventory_received_date
- second_account_required
- second_account_due_date
- second_account_received_date
- masters_fees_demanded
- masters_fees_paid
- masters_fees_gr_number
- ed_amount
- ed_demanded
- ed_paid
- ed_gr_number
- sd_amount
- sd_demanded
- sd_paid
- sd_gr_number
- acquittances_demanded
- acquittances_received
- power_of_attorney_endorsed_for_transfer
- proof_of_transfer_received
- filed_note
- remarks
```

## 14.6 Beneficiary Register Table

```text
estate_beneficiary_register
- id
- estate_file_id
- entry_date
- beneficiary_name
- book_no
- folio_no
- balance_to_date
- remarks
```

## 14.7 Document Index Table

```text
estate_document_index
- id
- estate_file_id
- folio_no
- description_of_document
- signature_and_date
- document_category
- scanned_document_id
- remarks
```

## 14.8 Scanned Documents Table

```text
estate_scanned_documents
- id
- estate_file_id
- scan_type
- file_name
- file_path
- file_format
- original_page_number
- folio_no
- document_description
- scan_date
- scanned_by
- scan_quality
- version_number
- checksum
- remarks
```

## 14.9 Quality Check Table

```text
estate_digitisation_quality_check
- id
- estate_file_id
- digitised_by
- digitisation_date
- verified_by
- verification_date
- physical_file_seen
- file_cover_captured
- beneficiary_register_captured
- document_index_captured
- all_available_documents_scanned
- rescan_required
- data_capture_status
- quality_control_remarks
```

---

# 15. Suggested Validation Rules

Because the objective is digitisation of existing records and not business-process enforcement, validation should be light and should not block capture unnecessarily.

## 15.1 Recommended mandatory fields

The following should be mandatory:

- Estate File No.
- Estate of the Late
- Master’s Number, where available
- Digitised By
- Digitisation Date
- Scan Type for uploaded files
- Uploaded File

## 15.2 Soft validation warnings

The system may warn, but should not block, where:

- Date fields are blank.
- Master’s Number is missing.
- No scanned cover is attached.
- No document index entries are captured.
- Scan quality is marked poor.
- The same estate file number already exists.
- The physical file was not verified.

## 15.3 Duplicate checking

The system should check possible duplicates using:

- Estate File No.
- Master’s Number
- Estate of the Late
- Uploaded file checksum

Duplicates should be flagged for review, not automatically rejected.

---

# 16. Recommended File Naming Convention

A consistent naming convention should be used for scanned documents.

## 16.1 Suggested format

```text
[EstateFileNo]_[MasterNo]_[DocumentType]_[FolioNo]_[YYYYMMDD]_[Version].pdf
```

## 16.2 Example

```text
E123_2026_E45_2026_FileCover_Folio001_20260612_V1.pdf
```

## 16.3 Naming rules

- Replace spaces with underscores.
- Avoid special characters.
- Use standard document type names.
- Use version numbers for re-scans.
- Preserve the original scan even if a corrected scan is uploaded.

---

# 17. Recommended Digital File Structure

The soft-copy estate file should be organised as follows:

```text
Estate File
│
├── 01_File_Cover
│   ├── Main_File_Cover.pdf
│   ├── Beneficiary_Register.pdf
│   └── Document_Index.pdf
│
├── 02_Preliminary_Documents
│   ├── Death_Notice.pdf
│   ├── Death_Certificate.pdf
│   ├── Inventory.pdf
│   └── Will.pdf
│
├── 03_Letters_of_Administration
│
├── 04_Accounts
│
├── 05_Transfers
│
├── 06_Receipts_and_Payments
│
├── 07_Correspondence
│
└── 08_Other_Documents
```

This structure is only for document organisation and retrieval. It should not be treated as a business workflow.

---

# 18. Digital Capture Workflow for File Digitisation Only

The recommended digitisation workflow is:

1. Receive physical file.
2. Confirm estate file number and Master’s number.
3. Scan the main file cover.
4. Scan the beneficiary register sheet.
5. Scan the document index sheet.
6. Capture file identification details.
7. Capture preliminary checklist details.
8. Capture letters of administration details.
9. Capture accounts checklist details.
10. Capture beneficiary register rows.
11. Capture document index rows.
12. Upload and link scanned documents.
13. Perform quality check.
14. Mark file as digitally captured.
15. Verify digital copy against physical file.
16. Mark record as verified.
17. Store physical file reference/location.

---

# 19. User Roles for Digitisation

## 19.1 Data Capture Officer

Captures file cover information and document index details.

## 19.2 Scanning Officer

Scans file covers and supporting documents and uploads them to the correct estate file.

## 19.3 Verification Officer

Checks whether the captured fields match the physical file.

## 19.4 Records Supervisor

Approves the digitisation record as complete and resolves unclear cases.

## 19.5 System Administrator

Manages user accounts, document storage, backups, and access control.

---

# 20. Access Control

The system should apply basic access control:

| User Role | Access |
|---|---|
| Data Capture Officer | Create and edit draft digitisation records. |
| Scanning Officer | Upload and classify scanned documents. |
| Verification Officer | Review and mark records as verified or requiring correction. |
| Records Supervisor | View all records, approve completion, resolve issues. |
| System Administrator | Technical administration only. |
| Read-Only User | Search and view verified digital files. |

---

# 21. Audit Trail Requirements

The system should record:

- who created the digital file record;
- who edited each section;
- who uploaded each scanned document;
- who verified the record;
- date and time of each change;
- previous and new values for edited fields;
- deleted or replaced document versions;
- reason for correction where provided.

---

# 22. Reporting Requirements

The digitisation system should produce simple operational reports:

1. Number of estate files digitised.
2. Number of estate files pending verification.
3. Number of files requiring re-scan.
4. Number of files with missing key metadata.
5. Number of documents uploaded per file.
6. Files digitised by officer.
7. Files digitised by region or office.
8. Files verified during a selected period.
9. Duplicate file number report.
10. Poor scan quality report.

---

# 23. Recommended Search Fields

The soft-copy file system should allow search by:

- Estate File No.
- Master’s Number
- Estate of the Late
- Name of Executor/s
- Attorney/s / Bank
- Beneficiary Name
- Folio No.
- Document Description
- Document Category
- Digitisation Status
- Region / Office
- Physical File Location

---

# 24. Sample JSON Representation

```json
{
  "estate_file_no": "",
  "estate_of_late": "",
  "masters_number": "",
  "officer_acting_as_master": "",
  "cover_prefix": "EH",
  "executors": [],
  "attorneys_bank": "",
  "preliminary": {
    "death_notice_received_on": "",
    "death_notice_copies": 2,
    "death_notice_fee": ".25c",
    "will_type": "",
    "will_received_on": "",
    "will_copies": "2/3",
    "will_fee": "E1.00",
    "inventory_received_on": "",
    "inventory_copies": 2,
    "inventory_fee": ".50c",
    "external_death_certificate_received_on": ""
  },
  "letters_of_administration": {
    "dative_meeting_advertised_on": "",
    "dative_meeting_held_on": "",
    "security_granted_on": "",
    "security_amount": "",
    "reseal_advert_date": "",
    "reseal_expiry_date": "",
    "letters_type": "",
    "letters_issued_on": ""
  },
  "accounts": {
    "first_ld_account_due_date": "",
    "first_ld_account_received_date": "",
    "approved": "",
    "executors_inventory_received_date": "",
    "second_account_required": "",
    "second_account_due_date": "",
    "second_account_received_date": "",
    "masters_fees_demanded": "",
    "masters_fees_paid": "",
    "masters_fees_gr_number": "",
    "ed_demanded": "",
    "ed_paid": "",
    "ed_gr_number": "",
    "sd_demanded": "",
    "sd_paid": "",
    "sd_gr_number": "",
    "acquittances_demanded": "",
    "acquittances_received": "",
    "power_of_attorney_endorsed_for_transfer": "",
    "proof_of_transfer_received": "",
    "filed": ""
  },
  "beneficiary_register": [
    {
      "date": "",
      "name_of_beneficiary": "",
      "book_no": "",
      "folio_no": "",
      "balance_to_date": ""
    }
  ],
  "document_index": [
    {
      "folio_no": "",
      "description_of_document": "",
      "signature_and_date": ""
    }
  ],
  "digitisation_metadata": {
    "digitised_by": "",
    "digitisation_date": "",
    "verified_by": "",
    "verification_date": "",
    "scan_quality": "",
    "status": ""
  }
}
```

---

# 25. Implementation Notes for Developers

1. The digital form should mirror the physical file cover as closely as possible.
2. The system must allow incomplete data because some historical files may have blank fields.
3. The system must preserve scanned images as evidence of the original file.
4. The digital metadata should not override the original record.
5. The interface should support manual capture from handwritten file covers.
6. The system should allow remarks for unclear handwriting.
7. Each scanned document should be linked to the estate file and, where possible, to a folio number.
8. The system should keep original and corrected versions of scans.
9. The digitisation process should include verification before the file is marked complete.
10. The interface should be simple enough for clerical officers to use during bulk digitisation.

---

# 26. Conclusion

The provided images show that the estate hard-copy file cover functions as a manual control sheet for identifying the estate file, recording preliminary documents, noting letters of administration, tracking account-related items, listing beneficiaries, and maintaining a document folio index.

The digitisation interface should therefore focus on faithfully capturing this information and linking it to scanned copies of the physical documents. It should not attempt to automate the legal or administrative estate process at this stage. Its primary value is to create a searchable, verifiable, and well-organised digital soft copy of the original hard-copy estate file.
