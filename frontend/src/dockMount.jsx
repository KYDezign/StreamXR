import { createRoot } from 'react-dom/client';
import Dock from './Dock';

function mount() {
  if (document.getElementById('sx-dock-host')) return;
  const host = document.createElement('div');
  host.id = 'sx-dock-host';
  document.body.appendChild(host);
  createRoot(host).render(<Dock />);
}
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', mount, { once: true });
} else {
  mount();
}
