/**
 * Category values known to the serving model, read from the fitted OneHotEncoder in
 * champion-v1.0.0 (bundle_hash 6638420e4c05…).
 * Values outside these lists are silently ignored by the encoder (handle_unknown="ignore"),
 * so intake offers only these. Regenerate if the champion bundle changes.
 */
export const MODEL_CATEGORIES = {
  "NAME_CONTRACT_TYPE": [
    "Cash loans",
    "Revolving loans"
  ],
  "NAME_INCOME_TYPE": [
    "Businessman",
    "Commercial associate",
    "Maternity leave",
    "Pensioner",
    "State servant",
    "Student",
    "Unemployed",
    "Working"
  ],
  "OCCUPATION_TYPE": [
    "Accountants",
    "Cleaning staff",
    "Cooking staff",
    "Core staff",
    "Drivers",
    "HR staff",
    "High skill tech staff",
    "IT staff",
    "Laborers",
    "Low-skill Laborers",
    "Managers",
    "Medicine staff",
    "Private service staff",
    "Realty agents",
    "Sales staff",
    "Secretaries",
    "Security staff",
    "Waiters/barmen staff"
  ],
  "ORGANIZATION_TYPE": [
    "Advertising",
    "Agriculture",
    "Bank",
    "Business Entity Type 1",
    "Business Entity Type 2",
    "Business Entity Type 3",
    "Cleaning",
    "Construction",
    "Culture",
    "Electricity",
    "Emergency",
    "Government",
    "Hotel",
    "Housing",
    "Industry: type 1",
    "Industry: type 10",
    "Industry: type 11",
    "Industry: type 12",
    "Industry: type 13",
    "Industry: type 2",
    "Industry: type 3",
    "Industry: type 4",
    "Industry: type 5",
    "Industry: type 6",
    "Industry: type 7",
    "Industry: type 8",
    "Industry: type 9",
    "Insurance",
    "Kindergarten",
    "Legal Services",
    "Medicine",
    "Military",
    "Mobile",
    "Other",
    "Police",
    "Postal",
    "Realtor",
    "Religion",
    "Restaurant",
    "School",
    "Security",
    "Security Ministries",
    "Self-employed",
    "Services",
    "Telecom",
    "Trade: type 1",
    "Trade: type 2",
    "Trade: type 3",
    "Trade: type 4",
    "Trade: type 5",
    "Trade: type 6",
    "Trade: type 7",
    "Transport: type 1",
    "Transport: type 2",
    "Transport: type 3",
    "Transport: type 4",
    "University",
    "XNA"
  ],
  "FLAG_OWN_CAR": [
    "N",
    "Y"
  ],
  "FLAG_OWN_REALTY": [
    "N",
    "Y"
  ],
  "NAME_HOUSING_TYPE": [
    "Co-op apartment",
    "House / apartment",
    "Municipal apartment",
    "Office apartment",
    "Rented apartment",
    "With parents"
  ],
  "NAME_TYPE_SUITE": [
    "Children",
    "Family",
    "Group of people",
    "Other_A",
    "Other_B",
    "Spouse, partner",
    "Unaccompanied"
  ],
  "WEEKDAY_APPR_PROCESS_START": [
    "FRIDAY",
    "MONDAY",
    "SATURDAY",
    "SUNDAY",
    "THURSDAY",
    "TUESDAY",
    "WEDNESDAY"
  ]
};

/**
 * Display labels for the dataset's raw category values. DISPLAY ONLY: the value sent to the
 * API is always the encoder's category from MODEL_CATEGORIES.
 */
export function categoryLabel(value) {
  if (value === 'XNA') return 'Not specified';
  const match = /^(Business Entity|Industry|Trade|Transport): type (\d+)$/i.exec(String(value));
  if (match) return `${match[1] === 'Business Entity' ? 'Business entity' : match[1]} (category ${match[2]})`;
  const entity = /^Business Entity Type (\d+)$/.exec(String(value));
  if (entity) return `Business entity (category ${entity[1]})`;
  return value;
}

/** SelectField options for a MODEL_CATEGORIES field: friendly label, exact encoder value. */
export function categoryOptions(field) {
  return MODEL_CATEGORIES[field].map((value) => ({ value, label: categoryLabel(value) }));
}

export const ORGANIZATION_NOTE =
  "Employer types are the dataset's anonymised categories (for example \"category 3\"), not named industries.";
