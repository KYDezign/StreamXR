import React from 'react';
import RoyAvatar from './RoyAvatar';
import './RoyChat.css';

export function RoyIntro({project}) {
  return <div className="empty roy-intro">
    <RoyAvatar id="roy" size={112}/>
    <h2>{project ? project.name : 'Я Рой. Что обсудим?'}</h2>
    <p>{project ? 'Продолжим разговор в контексте проекта.' : 'Можно просто поговорить. Если понадобится проект, я открою его сам.'}</p>
  </div>;
}
