import { useEffect, useId, useRef, useState } from 'react';
import { formFor, providers } from './interfaceModel';

export default function ObjectForm({ object, initial = {}, editing = false, onSave, onClose, children }) {
  const spec = formFor(object);
  const title = useId(), modal = useRef(null), sending = useRef(false);
  const [draft, setDraft] = useState(initial);
  const [pending, setPending] = useState(false), [error, setError] = useState('');
  useEffect(() => {
    const element = modal.current;
    element.showModal();
    return () => element.close();
  }, []);
  async function submit(event) {
    event.preventDefault();
    if (sending.current) return;
    sending.current = true;
    setPending(true);
    setError('');
    try {
      const value = { ...draft };
      for (const field of spec.fields) {
        if (!field.preserveWhitespace && typeof value[field.key] === 'string') value[field.key] = value[field.key].trim();
        if (field.required && !String(value[field.key] ?? '').trim().length) throw new Error('Заполните поле «' + field.label + '».');
        if (field.control === 'number') value[field.key] = Number(value[field.key]);
      }
      await onSave(value, event.nativeEvent.submitter?.value);
      onClose();
    } catch (cause) {
      setError(cause?.message || String(cause));
    } finally { sending.current = false; setPending(false); }
  }
  return <dialog ref={modal} className="sx-object-form" aria-labelledby={title}
    data-object={object} data-state={pending ? 'saving' : error ? 'error' : editing ? 'editing' : 'creating'}
    onCancel={event => { event.preventDefault(); if (!sending.current) onClose(); }}>
    <form onSubmit={submit} aria-busy={pending}>
      <h3 id={title}>{editing ? spec.edit : spec.create}</h3>
      {spec.external && <p>{spec.external}</p>}
      <fieldset disabled={pending}>
        {spec.fields.map(field => {
          const props = { value:draft[field.key] ?? '', required:field.required,
            disabled:Boolean(editing && field.identity), name:field.key,
            onChange:e => {setDraft({...draft,[field.key]:e.target.value});setError('');} };
          const options = field.optionsFrom === 'providers' ? providers.map(p=>[p.id,p.label]) : field.options;
          return <label key={field.key}>{field.label}
            {field.control === 'select' ? <select {...props} data-stream-action="select">
              {props.value && !options.some(([id])=>id===props.value) && <option>{props.value}</option>}
              {options.map(([id,name])=><option key={id} value={id}>{name}</option>)}</select>
              : field.control === 'textarea' ? <textarea {...props} data-stream-action="fill" rows={field.rows || 2}/>
              : <input {...props} data-stream-action="fill" type={field.control} min={field.min} max={field.max}/>}
          </label>;
        })}
      </fieldset>
      {error && <p role="alert">{error}</p>}
      {pending && <p role="status">{spec.external ? 'Ожидаем ответ GitHub…' : 'Сохраняем…'}</p>}
      <footer><button type="button" disabled={pending} onClick={onClose}>Отмена</button>
        <button type="submit" disabled={pending}>{spec.submit}</button></footer>
      {children && <fieldset disabled={pending}>{children}</fieldset>}
    </form>
  </dialog>;
}
