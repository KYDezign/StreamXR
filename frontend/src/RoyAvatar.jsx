import portrait from './roy.png';

export { portrait as royPortrait };

export default function RoyAvatar({ id, size = 32 }) {
  if (id !== 'roy') return null;
  return <img className="roy-face" src={portrait} width={size} height={size} alt="" draggable={false}
    style={{ flex: 'none', verticalAlign: 'middle', marginRight: 8 }} />;
}
