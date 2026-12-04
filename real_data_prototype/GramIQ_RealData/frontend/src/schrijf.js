// Schrijven naar de backend. Altijd JSON (de backend weigert iets anders: bescherming tegen CSRF).
// De login (HTTP Basic) stuurt de browser zelf mee; de beheerderscode enkel als die gegeven is.
export async function schrijf(api, methode, pad, body, beheerCode) {
  const headers = { 'Content-Type': 'application/json' };
  if (beheerCode) headers['X-GramIQ-Beheer'] = beheerCode;
  const r = await fetch(`${api}${pad}`, { method: methode, headers, body: JSON.stringify(body) });
  let data = null;
  try { data = await r.json(); } catch { /* leeg antwoord */ }
  if (!r.ok) {
    const d = data?.detail;
    const tekst = Array.isArray(d) ? d.map((f) => `${f.veld.replace(/^body\.?/, '') || 'invoer'}: ${f.fout}`).join(' · ')
      : (d || `Fout ${r.status}`);
    throw new Error(tekst);
  }
  return data;
}
