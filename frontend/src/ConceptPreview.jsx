import { useState } from 'react';
import observations from '../../docs/design-system/revision.json';
import design from '../../docs/design-system/stream-ds.json';

const previews = import.meta.glob('../../docs/design-system/previews/*.png', { eager: true, import: 'default' });
const original = 'https://www.figma.com/design/' + design.source + '/Stream-DS';

export default function ConceptPreview() {
  const [key, setKey] = useState(design.screens[0].key);
  const [page, setPage] = useState(design.components[0].page);
  const [message, setMessage] = useState('');
  const screen = design.screens.find(item => item.key === key);
  const link = original + '?node-id=' + screen.id.replace(':', '-');
  const pages = Array.from(new Set(design.components.map(item => item.page)));
  async function copyBrief(editor) {
    const brief = 'Откройте экран «' + screen.title + '» в оригинале Stream DS (' + link + '). ' +
      (editor === 'Figma' ? 'Проверьте страницу и ID узла через StreamXR Bridge перед изменением.'
        : 'Составьте план переноса в ' + editor + ' с учётом компонентов, токенов и состояний этого экрана.');
    try {
      await navigator.clipboard.writeText(brief);
      setMessage('Поручение для ' + editor + ' скопировано.');
    } catch { setMessage(brief); }
  }
  return <section className="section ds-concept">
    <h2>Stream DS</h2>
    <div className="row">
      <label>Экран <select value={key} onChange={event => { setKey(event.target.value); setMessage(''); }}>
        {design.screens.map(item => <option key={item.key} value={item.key}>{item.title}</option>)}
      </select></label>
      <a href={link} target="_blank" rel="noreferrer">Открыть в Figma ↗</a>
    </div>
    <img className="ds-concept-preview" src={previews['../../docs/design-system/previews/' + key + '.png']}
      alt={'Макет экрана «' + screen.title + '» из Stream DS'} />
    <p>{screen.flow}</p>
    <details><summary>Проверка сценария</summary>
      <p>{screen.destinations.join(' · ')}</p>
      <ul>{observations.filter(item => item.screen === key).map(item => <li key={item.id}>
        <a href={original + '?node-id=' + item.link.replace(':', '-')} target="_blank" rel="noreferrer">{item.title}</a>
        {' · ' + item.status}
      </li>)}</ul>
    </details>
    <details><summary>Компоненты библиотеки</summary>
      <label>Раздел <select value={page} onChange={event => setPage(event.target.value)}>
        {pages.map(name => <option key={name}>{name}</option>)}
      </select></label>
      <ul>{design.components.filter(item => item.page === page).map(item =>
        <li key={item.id}><a href={original + '?node-id=' + item.id.replace(':', '-')} target="_blank" rel="noreferrer">
          {item.name}</a>{item.variants.length > 0 && ' · ' + item.variants.length + ' вар.'}</li>)}</ul>
    </details>
    <details><summary>Подготовить поручение</summary>
      <div className="row">{['Figma', 'Blender', 'Unreal Engine'].map(editor =>
        <button type="button" className="ghost" key={editor} onClick={() => copyBrief(editor)}>{editor}</button>)}</div>
    </details>
    <p role="status">{message}</p>
  </section>;
}
