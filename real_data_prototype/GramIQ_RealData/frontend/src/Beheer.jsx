import React, { useCallback, useEffect, useState } from 'react';
import { schrijf } from './schrijf.js';

// Beheer: weegschaal <-> product koppelen, tarra, (de)activeren, producten toevoegen.
// Vraagt de beheerderscode (GRAMIQ_BEHEER_WACHTWOORD); die blijft enkel in het geheugen van
// deze pagina en verdwijnt bij herladen. Medewerkers hebben hem niet nodig.

const getal = (s) => parseFloat(String(s).replace(',', '.'));

function WeegschaalRij({ w, producten, api, code, onOpgeslagen }) {
  const [naam, setNaam] = useState(w.naam || '');
  const [product, setProduct] = useState(w.product_id ?? '');
  const [tarra, setTarra] = useState(String(w.tarra_gram ?? 0));
  const [actief, setActief] = useState(!!w.actief);
  const [melding, setMelding] = useState(null);
  const [bezig, setBezig] = useState(false);

  // enkel wat echt veranderde meesturen (een ander product of tarra herstart de voorspelling)
  const wijzigingen = {};
  if (naam !== (w.naam || '')) wijzigingen.naam = naam;
  if (String(product) !== String(w.product_id ?? '')) wijzigingen.product_id = product === '' ? null : Number(product);
  if (getal(tarra) !== (w.tarra_gram ?? 0)) wijzigingen.tarra_gram = getal(tarra);
  if (actief !== !!w.actief) wijzigingen.actief = actief;
  const veranderd = Object.keys(wijzigingen).length > 0;

  const opslaan = async () => {
    setBezig(true); setMelding(null);
    try {
      await schrijf(api, 'PUT', `/api/weegschalen/${w.id}`, wijzigingen, code);
      setMelding({ ok: true, tekst: 'Opgeslagen' });
      onOpgeslagen();
    } catch (e) {
      setMelding({ ok: false, tekst: e.message });
    } finally {
      setBezig(false);
    }
  };

  return (
    <tr style={{ borderBottom: '1px solid #ecf0f1' }}>
      <td style={{ padding: '8px' }}><strong>{w.id}</strong></td>
      <td style={{ padding: '8px' }}>
        <input className="lab-tijd" value={naam} maxLength={40} onChange={(e) => setNaam(e.target.value)} aria-label={`Naam weegschaal ${w.id}`} />
      </td>
      <td style={{ padding: '8px' }}>
        <select className="lab-tijd" value={product} onChange={(e) => setProduct(e.target.value)} aria-label={`Product op weegschaal ${w.id}`}>
          <option value="">— geen product —</option>
          {producten.map((p) => <option key={p.id} value={p.id}>{p.naam}</option>)}
        </select>
      </td>
      <td style={{ padding: '8px' }}>
        <input className="lab-tijd" type="number" step="1" min="-5000" max="50000" style={{ width: '90px' }}
          value={tarra} onChange={(e) => setTarra(e.target.value)} aria-label={`Tarra weegschaal ${w.id} in gram`} /> g
      </td>
      <td style={{ padding: '8px', textAlign: 'center' }}>
        <input type="checkbox" checked={actief} onChange={(e) => setActief(e.target.checked)} aria-label={`Weegschaal ${w.id} actief`} />
      </td>
      <td style={{ padding: '8px', color: '#7f8c8d', fontSize: '.85rem' }}>{w.laatst_gezien || '–'}</td>
      <td style={{ padding: '8px' }}>
        <button className="lab-knop accent" disabled={!veranderd || bezig} onClick={opslaan}>Opslaan</button>
        {melding && <div style={{ fontSize: '.8rem', color: melding.ok ? '#27ae60' : '#c0392b', marginTop: '4px' }}>{melding.tekst}</div>}
      </td>
    </tr>
  );
}

const LEEG_PRODUCT = { naam: '', stuk_gewicht_gram: '', capaciteit_gram: '', stuk_sd_gram: '', kassa_code: '', per_tros: false };

function NieuwProduct({ api, code, onToegevoegd }) {
  const [p, setP] = useState(LEEG_PRODUCT);
  const [melding, setMelding] = useState(null);
  const zet = (k) => (e) => setP({ ...p, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value });

  const toevoegen = async (e) => {
    e.preventDefault();
    setMelding(null);
    const body = {
      naam: p.naam.trim(), stuk_gewicht_gram: getal(p.stuk_gewicht_gram), capaciteit_gram: getal(p.capaciteit_gram),
      per_tros: p.per_tros,
    };
    if (p.stuk_sd_gram !== '') body.stuk_sd_gram = getal(p.stuk_sd_gram);
    if (p.kassa_code !== '') body.kassa_code = Number(p.kassa_code);
    try {
      const r = await schrijf(api, 'POST', '/api/producten', body, code);
      setMelding({ ok: true, tekst: `${r.naam} toegevoegd. Koppel het hierboven aan een weegschaal.` });
      setP(LEEG_PRODUCT);
      onToegevoegd();
    } catch (err) {
      setMelding({ ok: false, tekst: err.message });
    }
  };

  const veld = (label, k, extra = {}) => (
    <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '.85rem', color: '#555' }}>
      {label}
      <input className="lab-tijd" value={p[k]} onChange={zet(k)} {...extra} />
    </label>
  );

  return (
    <form onSubmit={toevoegen}>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: '12px', alignItems: 'end' }}>
        {veld('Naam', 'naam', { required: true, maxLength: 40 })}
        {veld('Gewicht per stuk (g)', 'stuk_gewicht_gram', { required: true, type: 'number', min: 1, max: 20000, step: 'any' })}
        {veld('Volle bak (g)', 'capaciteit_gram', { required: true, type: 'number', min: 1, max: 100000, step: 'any' })}
        {veld('Spreiding per stuk (g, optioneel)', 'stuk_sd_gram', { type: 'number', min: 0, max: 10000, step: 'any' })}
        {veld('Kassacode (optioneel)', 'kassa_code', { type: 'number', min: 1, step: 1 })}
        <label style={{ display: 'flex', gap: '6px', alignItems: 'center', fontSize: '.85rem', color: '#555' }}>
          <input type="checkbox" checked={p.per_tros} onChange={zet('per_tros')} /> per tros
        </label>
      </div>
      <div style={{ marginTop: '12px', display: 'flex', gap: '12px', alignItems: 'center', flexWrap: 'wrap' }}>
        <button className="lab-knop accent" type="submit">Product toevoegen</button>
        {melding && <span style={{ fontSize: '.85rem', color: melding.ok ? '#27ae60' : '#c0392b' }}>{melding.tekst}</span>}
      </div>
      <p className="lab-uitleg">
        Zonder kassacode geen bestelvoorstel. Het leeg-model kent enkel de producten waarop het getraind is;
        voor een nieuw product rekent GramIQ met de simpele regel (gewicht ÷ verbruik) tot het hertraind is.
      </p>
    </form>
  );
}

export default function Beheer({ api }) {
  const [code, setCode] = useState('');
  const [weegschalen, setWeegschalen] = useState([]);
  const [producten, setProducten] = useState([]);
  const [log, setLog] = useState([]);
  const [versie, setVersie] = useState(0);

  const laad = useCallback(() => {
    fetch(`${api}/api/weegschalen`).then((r) => r.json()).then(setWeegschalen).catch(() => {});
    fetch(`${api}/api/producten`).then((r) => r.json()).then(setProducten).catch(() => {});
    fetch(`${api}/api/wijzigingen?limiet=20`).then((r) => r.json()).then(setLog).catch(() => {});
  }, [api]);
  useEffect(laad, [laad]);
  const herlaad = () => { laad(); setVersie((v) => v + 1); };

  return (
    <div className="lab">
      <div className="lab-intro">
        <h2>⚙️ Beheer</h2>
        <p>
          Voor de beheerder (Lidl IT of het GramIQ-team): koppel elke weegschaal aan het product dat in de bak ligt.
          Een nieuwe weegschaal verschijnt hier vanzelf zodra ze een eerste meting stuurt. Elke wijziging komt in het logboek.
        </p>
      </div>

      <div className="lab-kaart">
        <label style={{ display: 'flex', gap: '10px', alignItems: 'center', flexWrap: 'wrap' }}>
          <strong>Beheerderscode</strong>
          <input className="lab-tijd" type="password" autoComplete="off" value={code} onChange={(e) => setCode(e.target.value)}
            placeholder="enkel voor de beheerder" />
        </label>
        <p className="lab-uitleg">
          De code blijft enkel in deze pagina en verdwijnt bij herladen. Na 10 foute pogingen wacht je een minuut.
        </p>
      </div>

      <div className="lab-kaart">
        <h2>Weegschalen</h2>
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '.92rem' }}>
            <thead>
              <tr style={{ textAlign: 'left', color: '#7f8c8d', borderBottom: '2px solid #ecf0f1' }}>
                <th style={{ padding: '8px' }}>Nr</th><th style={{ padding: '8px' }}>Naam</th><th style={{ padding: '8px' }}>Product</th>
                <th style={{ padding: '8px' }}>Tarra</th><th style={{ padding: '8px' }}>Actief</th>
                <th style={{ padding: '8px' }}>Laatste meting</th><th style={{ padding: '8px' }} />
              </tr>
            </thead>
            <tbody>
              {weegschalen.map((w) => (
                <WeegschaalRij key={`${w.id}-${versie}`} w={w} producten={producten} api={api} code={code} onOpgeslagen={herlaad} />
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="lab-kaart">
        <h2>Nieuw product</h2>
        <NieuwProduct api={api} code={code} onToegevoegd={herlaad} />
      </div>

      <div className="lab-kaart">
        <h2>Logboek</h2>
        {log.length === 0 ? <p className="lab-uitleg">Nog geen wijzigingen.</p> : (
          <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '.85rem', color: '#555' }}>
            {log.map((r) => <li key={r.id}><strong>{r.tijdstip}</strong> · {r.actie.replace('_', ' ')} · <code>{r.details}</code></li>)}
          </ul>
        )}
      </div>
    </div>
  );
}
