// Read-only intents. Never interpret writing, accepting, or multi-action requests here.
export function reviewQuery(text) {
  if(typeof text!=='string'||text.length>140)return false;
  const s=text.toLowerCase().replace(/ё/g,'е').replace(/[?.,!…:]/g,' ').replace(/\s+/g,' ').trim();
  const words=s.split(' ');
  if(!words.every(x=>/^(рой|пожалуйста|ну|и|а|же|уже|ли|что|как|там|есть|нового|новые|новый|последний|нам|тебе|он|дал|от|в|из|на|по|с|со|у|мне|еще|раз|проверь|проверить|посмотри|глянь|покажи|прочитай|скажи|ответ|ответил|ответы|написал|пришел|сообщение|сообщения|переписку|чат|чате|нолик[ау]?|тг|tg|telegram|телеграмм?[ае]?|решение|рецензента|проверке)$/.test(x)))return false;
  return words.some(x=>/^(проверь|проверить|глянь|посмотри|прочитай|покажи|скажи|что|ответил|есть|написал|пришел)$/.test(x))
    && words.some(x=>/^(тг|tg|telegram|телеграмм?[ае]?|нолик[ау]?|рецензента|ответил|написал|ответ|ответы)$/.test(x));
}

export async function inspectReview(call,scope,current,now=()=>Date.now()){
  const data=await call({action:'project_stream',...scope,inspect:true});
  if(!current() || data.project!==scope.project || data.session!==scope.session)throw Error('Сменился чат проекта.');
  const last=data.latest;
  const age=Math.floor(now()/1000)-data.polled;
  const fresh=!!data.polled && age>=0 && age<20;
  const sync=fresh?'Telegram · синхронизация '+new Date(data.polled*1000).toLocaleTimeString('ru-RU'):
    'Связь с Telegram не подтверждена. Показываю сохранённые данные.';
  const lines=[sync];
  if(!data.goal)lines.push('В этой сессии нет привязанной переписки с Ноликом.');
  else if(!last)lines.push('В журнале цели №'+data.goal+' пока нет ответа Нолика.');
  else lines.push('Цель №'+data.goal+' · Нолик · сообщение №'+last.mid);
  if(data.work?.label)lines.push(data.work.label);
  if(data.work?.detail)lines.push(data.work.detail);
  return {content:lines.join('\n'),reviewId:last?.id,reviewMid:last?.mid,reviewGoal:data.goal};
}


const report=/^(?:рой[,\s]+)?(?:напиши|отправь|передай|сообщи)\s+нолику\s+(?:результат(?:ы)?|отч[её]т)(?:\s+и\s+(?:прими следующую задачу|продолжай(?: работу)?))?[.!]*$/iu;
const requestPeer=/^(?:рой[,\s]+)?(?:спроси|узнай|уточни)\s+у\s+нолика(?:\s*[,:\u2014-]?\s+|$)/iu;
const address=/^нолик(?:$|\s*[,:\u2014!])/iu;
const proceed=/(?:[,;]\s*|\s+и\s+)(?:затем\s+)?(?:продолжай|продолжи)(?:\s+работу)?[.!]*$/iu;
export function addressedToPeer(value){
  return typeof value==='string' && (report.test(value.trim()) || address.test(value.trim()) || requestPeer.test(value.trim()));
}
export function questionForPeer(value){
  if(!addressedToPeer(value))return '';
  const source=value.trim();
  if(report.test(source))return 'Только номер цели и итоги проверок E. Без переписки, файлов и путей.';
  return (requestPeer.test(source)?source.replace(requestPeer,''):source.replace(/^нолик[\s,:!?—-]+/iu,'')).replace(proceed,'').trim();
}
export function resumeIntent(value){
  return /^(?:рой[,\s]+)?(?:продолжи|продолжай|возобнови)(?:\s+(?:работу|задачу|проверку|выполнение|текущую задачу))?[.!]*$/iu.test(value.trim())
    || (report.test(value.trim()) && /\sи\s/iu.test(value))
    || (addressedToPeer(value) && proceed.test(value.trim()));
}
