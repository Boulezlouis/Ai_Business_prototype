import React, { useState } from 'react';
import { schrijf } from './schrijf.js';

// Aanmeldpagina met de gedeelde filiaallogin. De backend zet een sessiecookie (HttpOnly,
// dus onleesbaar voor JavaScript); deze pagina bewaart zelf geen wachtwoord.
export default function Login({ api, onAangemeld }) {
  const [gebruiker, setGebruiker] = useState('');
  const [wachtwoord, setWachtwoord] = useState('');
  const [fout, setFout] = useState(null);
  const [bezig, setBezig] = useState(false);

  const aanmelden = async (e) => {
    e.preventDefault();
    setBezig(true); setFout(null);
    try {
      await schrijf(api, 'POST', '/api/login', { gebruiker: gebruiker.trim(), wachtwoord });
      setWachtwoord('');
      onAangemeld();
    } catch (err) {
      setFout(err.message);
      setWachtwoord('');
    } finally {
      setBezig(false);
    }
  };

  return (
    <main className="login">
      <form className="login-kaart" onSubmit={aanmelden}>
        <div className="login-logo" aria-hidden="true">⚖️</div>
        <h1>GramIQ</h1>
        <p className="login-sub">Groenteafdeling · meld je aan met de filiaallogin</p>

        <label htmlFor="gebruiker">Gebruiker</label>
        <input id="gebruiker" autoComplete="username" autoCapitalize="none" spellCheck="false" required autoFocus
          value={gebruiker} onChange={(e) => setGebruiker(e.target.value)} />

        <label htmlFor="wachtwoord">Wachtwoord</label>
        <input id="wachtwoord" type="password" autoComplete="current-password" required
          value={wachtwoord} onChange={(e) => setWachtwoord(e.target.value)} />

        <div className="login-fout" role="alert">{fout}</div>

        <button type="submit" disabled={bezig}>{bezig ? 'Aanmelden …' : 'Aanmelden'}</button>

        <p className="login-voet">
          Wachtwoord vergeten? Vraag het aan de filiaalmanager.<br />
          GramIQ houdt niet bij wie zich aanmeldt.
        </p>
      </form>
    </main>
  );
}
