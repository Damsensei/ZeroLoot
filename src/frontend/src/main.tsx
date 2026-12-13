import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import { App } from './App';
import { applyTheme, readStoredPreference, resolveTheme } from './theme/theme';
import './styles.css';

// Apply the theme before the first render to avoid a flash of the wrong theme.
applyTheme(resolveTheme(readStoredPreference()));

const container = document.getElementById('root');
if (!container) throw new Error('Missing #root element');

createRoot(container).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
