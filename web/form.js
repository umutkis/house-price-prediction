const form = document.querySelector("#prediction-form");
const exampleButton = document.querySelector("#example");
const submitButton = form.querySelector('button[type="submit"]');
const errorMessage = document.querySelector("#form-error");
const placeholder = document.querySelector("#result-placeholder");
const price = document.querySelector("#price");
const saved = document.querySelector("#saved");
const orientationInputs = form.querySelectorAll('[name="orientation"]');
const oppositeDirection = { North: "South", South: "North", East: "West", West: "East" };
const numberFields = [
  "rooms", "halls", "gross_sqm", "net_sqm", "building_age", "bathroom_count", "total_floors", "floor",
];
const checkboxFields = ["furnished", "is_in_complex", "credit_eligible", "exchange"];
const categoryFields = [
  "district", "neighborhood", "floor_category", "heating_type", "usage_status", "deed_status",
];
const translations = {
  "Air Conditioning": "Klima",
  "Combi Boiler": "Kombi",
  "Floor Radiator": "Kat kaloriferi",
  "No Heating": "Isıtma yok",
  "Not Specified": "Belirtilmemiş",
  Stove: "Soba",
  "Central (Metered)": "Merkezi (pay ölçerli)",
  "Underfloor Heating": "Yerden ısıtma",
  Central: "Merkezi",
  "Gas Stove": "Doğalgaz sobası",
  "Fan Coil Unit": "Fan coil",
  VRV: "VRV",
  "Heat Pump": "Isı pompası",
  Solar: "Güneş enerjisi",
  Fireplace: "Şömine",
  Vacant: "Boş",
  "Owner-occupied": "Mülk sahibi oturuyor",
  "Tenant-occupied": "Kiracı oturuyor",
  "Land Title": "Arsa tapulu",
  "Construction Easement": "Kat irtifaklı",
  "Condominium Title": "Kat mülkiyetli",
  "Shared Title": "Hisseli tapu",
  "Foreign Owner": "Yabancı mülk sahibi",
  "No Title Deed": "Tapusuz",
  "Freehold Title": "Müstakil tapu",
  "Cooperative Share": "Kooperatif hisseli",
  "Foundation/Association": "Vakıf / dernek",
  "Usufruct Right": "İntifa hakkı",
};
const example = {
  district: "Kadıköy", neighborhood: "Kozyatağı", rooms: 3, halls: 1,
  gross_sqm: 120, net_sqm: 98, building_age: 12, total_floors: 5,
  bathroom_count: 2, floor: 3, heating_type: "Combi Boiler",
  usage_status: "Vacant", deed_status: "Condominium Title",
  is_in_complex: true, credit_eligible: true,
};
const currency = new Intl.NumberFormat("tr-TR", { style: "currency", currency: "TRY" });

function showError(message) {
  errorMessage.textContent = message;
  errorMessage.hidden = !message;
}

function updateOrientationChoices() {
  const selected = new Set([...orientationInputs].filter(input => input.checked).map(input => input.value));
  for (const input of orientationInputs) {
    input.disabled = !input.checked && (selected.size >= 2 || selected.has(oppositeDirection[input.value]));
  }
}

for (const input of orientationInputs) {
  input.addEventListener("change", updateOrientationChoices);
}

async function loadOptions() {
  submitButton.disabled = true;
  exampleButton.disabled = true;
  try {
    const response = await fetch("/options");
    if (!response.ok) throw new Error();
    const options = await response.json();
    for (const [field, values] of Object.entries(options)) {
      const control = field === "neighborhood"
        ? document.querySelector("#neighborhoods")
        : form.elements.namedItem(field);
      const label = (value) => translations[value] || value;
      const sorted = [...values].sort((a, b) => label(a).localeCompare(label(b), "tr"));
      control.append(...sorted.map((value) => new Option(label(value), value)));
    }
    submitButton.disabled = false;
    exampleButton.disabled = false;
  } catch {
    showError("Konut seçenekleri yüklenemedi. Sayfayı yenileyip tekrar dene.");
  }
}

exampleButton.addEventListener("click", () => {
  form.reset();
  for (const [field, value] of Object.entries(example)) {
    const control = form.elements.namedItem(field);
    if (control.type === "checkbox") control.checked = value;
    else control.value = value;
  }
  for (const option of orientationInputs) {
    option.checked = ["North", "East"].includes(option.value);
  }
  updateOrientationChoices();
  showError("");
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  showError("");
  price.hidden = true;
  saved.hidden = true;
  placeholder.hidden = false;
  const data = new FormData(form);
  const payload = {};
  for (const field of numberFields) {
    const value = data.get(field);
    if (value !== "") payload[field] = Number(value);
  }
  for (const field of categoryFields) {
    const value = data.get(field).trim();
    if (value) payload[field] = value;
  }
  for (const field of checkboxFields) payload[field] = data.has(field);
  payload.orientation = data.getAll("orientation");
  if (!payload.neighborhood) {
    showError("Mahalle adını gir.");
    return;
  }
  if (payload.net_sqm > payload.gross_sqm) {
    showError("Net alan brüt alandan büyük olamaz.");
    return;
  }

  submitButton.disabled = true;
  placeholder.textContent = "Tahmin hesaplanıyor…";
  try {
    const response = await fetch("/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await response.json();
    if (!response.ok) {
      const message = typeof result.detail === "string" ? result.detail : "Konut bilgilerini kontrol et.";
      throw new Error(message);
    }
    price.textContent = currency.format(result.predicted_price_tl);
    price.hidden = false;
    saved.hidden = false;
    placeholder.hidden = true;
  } catch (error) {
    showError(error instanceof TypeError ? "Sunucuya ulaşılamadı. Tekrar dene." : error.message);
  } finally {
    placeholder.textContent = "Konut bilgilerini doldurduğunda tahmin burada görünecek.";
    submitButton.disabled = false;
  }
});

updateOrientationChoices();
loadOptions();
