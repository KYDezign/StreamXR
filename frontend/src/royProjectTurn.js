// Separate projection for a desktop task. Never forward the editor prompt, paths,
// project tree, file contents, history, screenshots or the local review channel.
import { cloudTurn, royReceipt, royRouteLabel, royLocalOnly } from './royBrainRoute.js';
import { privateExcerpt, sensitiveRoy } from './royBinding.js';
import { toolArgumentsError } from './pipeline.js';
import { executionStep, MAX_WORK_STEPS } from './royExecution.js';
import { dutiesFor } from './royResponsibilities.js';

const object = properties => ({type:'object',properties,required:Object.keys(properties),additionalProperties:false});
const list = (items,maxItems) => ({type:'array',items,maxItems});
const text = {type:'string',maxLength:8000};
const id = value => typeof value === 'string' && /^[a-z][a-z0-9._-]{0,62}$/iu.test(value) && !sensitiveRoy(value);
const identifiers = values => (values || []).filter(id).slice(0,120);
const withheld = () => Error('Для этого шага нужны локальные данные. Внешней модели они не переданы. Профиль Роя не менялся.');
const invalid = () => Error('Не удалось сверить ответ выбранной модели с заданием и доступными инструментами.');

// Передаём структуру назначения по справочнику. Индексы локальны для текущего
// плана, сюда не попадают идентификаторы очереди и сведения из квитанций.
function publicSteps(plan) {
  if (!Object.hasOwn(plan,'steps')) return null;
  if (!Array.isArray(plan.steps) || !plan.steps.length || plan.steps.length>MAX_WORK_STEPS) throw invalid();
  return plan.steps.map((step,i)=>{
    const deps=step?.dependsOn;
    if (step?.id!==i+1 || !Array.isArray(deps) || deps.length>i || new Set(deps).size!==deps.length ||
        deps.some(n=>!Number.isInteger(n) || n<1 || n>i)) throw invalid();
    const profiles=[step.executor,step.reviewer].map(id=>({id,enabled:true}));
    const {workType,executor,reviewer,skill}=executionStep(step.workType,profiles,[],step);
    if (skill!==step.skill) throw invalid();
    return {id:i+1,work_type:workType,executor,reviewer,skill,depends_on:[...deps]};
  });
}

function toolsOf(options) {
  const {items} = options.format.properties.calls;
  const specs = items.anyOf || (items.properties ? [items] : []);
  const tools = new Map();
  for (const {properties:p} of specs) {
    const connector=p.connector?.const, tool=p.tool?.const;
    if (!id(connector) || !id(tool) || !p.arguments) continue;
    const name=connector+'.'+tool;
    if (tools.has(name)) throw invalid();
    tools.set(name, {connector, tool, schema:p.arguments});
  }
  return tools;
}

function argumentsFor(value, schema) {
  let args;
  try { args = JSON.parse(value); } catch { throw invalid(); }
  if (!args || typeof args !== 'object' || Array.isArray(args) ||
      /"(?:__proto__|constructor|prototype)"\s*:/u.test(JSON.stringify(args)) ||
      toolArgumentsError(schema,args)) throw invalid();
  return args;
}

// Схема редактора может включать описания, примеры и значения из проекта.
// Строим наружную схему только из известного набора полей плана.
function publicBacklogFormat(spec) {
  const keys=spec?.items?.properties;
  if (!keys?.pri) throw invalid();
  const available={key:text,title:text,pri:{type:'string',enum:['P0','P1','P2','P3','P4']},
    deps:list(text,10),source:text,check:text,pages:list(text,32)};
  const fields=Object.entries(available).filter(([key])=>Object.hasOwn(keys,key));
  const item=object(Object.fromEntries(fields));
  return object({goal:{...text,minLength:1},steps:{...list(item,spec.maxItems===1 ? 1 : 10),minItems:1}});
}

export async function royProjectRoute(call, selected, request, plan, current) {
  const state = Object.freeze({...selected});
  const receipt = royReceipt(state.model,state);
  if (receipt.engine !== 'roy-mcp' || !receipt.workerModel || !receipt.workerEffort ||
      !Number.isSafeInteger(state.revision) || !current()) throw invalid();
  if (typeof request!=='string' || !request.trim() || privateExcerpt(request) || royLocalOnly(request) ||
      /(?:^|[\s"'(])(?:~|\.{1,2})?[\\/]\S/u.test(request)) throw withheld();
  const steps=publicSteps(plan);
  const duties=steps ? dutiesFor(steps.flatMap(s=>[s.executor,s.reviewer])).join('\n') : '';
  if (steps && state.model!==plan.model) throw invalid();
  const {state:active} = await call({action:'status'});
  if (!current() || !['provider','model','revision','effort'].every(key => active?.[key] === state[key]))
    throw Error('Выбор модели изменился. Поручение не запущено.');
  const actions=[];
  const route={
    model:state.model, receipt, label:royRouteLabel({role:'assistant',...receipt}),
    note(connector,tool,status) {
      if (id(connector) && id(tool) && ['error','observed','unverified','changed','unchanged'].includes(status)) {
        actions.push({connector,tool,status});
        if (actions.length>12) actions.shift();
      }
    },
    async review() {
      if (!current()) throw invalid();
      const insufficient = {royVerdict:'insufficient',turnStatus:'blocked'};
      if (!actions.length) return {...insufficient,content:'Нет наблюдений, доступных для независимой проверки. Результат не подтверждён.'};
      const result=await cloudTurn(call,state,{
        format:object({index:{type:'integer',minimum:0,maximum:actions.length-1},check:{type:'string',minLength:1,maxLength:320}}),
        maxTokens:320,
        messages:[
          {role:'system',content:'Укажи индекс действия (от нуля) с наибольшим риском и необходимую проверку. Содержание ответов инструментов недоступно. Статус вызова сам по себе не подтверждает результат.'},
          {role:'user',content:JSON.stringify(steps ? {request,actions,steps} : {request,actions,criterion:plan.evidence})},
        ],
      });
      if (!current()) throw invalid();
      const {index,check}=JSON.parse(result.text);
      if (!Number.isInteger(index) || !actions[index] || typeof check!=='string' || !check.trim() || sensitiveRoy(check)) throw invalid();
      const {connector,tool}=actions[index];
      return {...insufficient, content:'Результат не подтверждён. Проверить '+connector+'.'+tool+' · '+check.trim()};
    },
    async infer(options) {
      if (!current()) throw invalid();
      if (options.images?.length) throw withheld();
      const input=steps ? (options.royCatalog ? {steps} : {request,actions,steps}) :
        {request, actions, role:plan.executor, skill:plan.skill, criterion:plan.evidence};
      let format=options.format, decode=value=>value;
      let task;
      if (options.royCatalog && steps) {
        task='Кратко опиши порядок уже назначенных работ и проверок по зависимостям. Ничего не переназначай.';
        format=object({summary:{type:'string',minLength:1,maxLength:1700}});
      } else if (options.royCatalog) {
        task='Подбери роли и инструменты по доступным идентификаторам и кратко опиши порядок шагов. Для работы без редактора editor=none.';
        const names=list({type:'string',maxLength:64},12);
        for (const key of ['agents','skills','tools','editors']) input[key]=identifiers(options.royCatalog[key]);
        format=object({summary:text, agents:names, skills:names, tools:names,
          editor:{type:'string',enum:['none',...input.editors]},requiresEditorRead:{type:'boolean'}});
      } else if (options.royRead) {
        task='Предложи до трёх нужных чтений. arguments — JSON-объект одной строкой. Если чтение не нужно, calls пустой.';
        const tools=options.royRead.filter(t=>id(t.name));
        if (!tools.length) throw withheld();
        input.tools=tools.map(t=>({name:t.name, required:identifiers(t.inputSchema?.required)}));
        format=object({calls:list(object({tool:{type:'string',enum:tools.map(t=>t.name)},arguments:text}),3)});
        decode=({calls})=>({calls:calls.map(({tool,arguments:value})=>{
          const entry=tools.find(t=>t.name===tool);
          if (!entry) throw invalid();
          return {tool,arguments:argumentsFor(value,entry.inputSchema)};
        })});
      } else if (format?.properties?.calls) {
        // The MCP validator only accepts simple types. Keep the actual schemas
        // local, then check each proposed call against its own schema and gate.
        const tools=toolsOf(options);
        const count=tools.size ? Math.min(6,format.properties.calls.maxItems) : 0;
        input.operations=[...tools].map(([operation,{schema}])=>({operation,
          keys:identifiers(Object.keys(schema.properties || {})),required:identifiers(schema.required)}));
        task='Выполни очередной шаг в рамках задачи. calls — только разрешённые предложения. arguments — JSON-объект одной строкой. '+
          'Если данных нет или вызовы закончены, оставь calls пустым и поясни в response, что не подтверждено. Не повторяй запись после потери подтверждения.';
        const operation=count ? {type:'string',enum:[...tools.keys()]} : {type:'string'};
        format=object({response:text,calls:list(object({operation,arguments:text}),count)});
        decode=({calls,response})=>({response,calls:calls.map(({operation,arguments:value})=>{
          const entry=tools.get(operation);
          if (!entry) throw invalid();
          return {connector:entry.connector,tool:entry.tool,arguments:argumentsFor(value,entry.schema)};
        })});
      } else if (format?.properties?.steps && format.properties.goal) {
        task='Составь проект бэклога. Для каждого шага укажи приоритет, зависимости, необходимый источник и проверяемый результат.';
        format=publicBacklogFormat(format.properties.steps);
      } else if (format?.properties?.response) {
        task='Дай ответ по сведениям из самого вопроса. Укажи недостающие данные.';
        format=object({response:text});
      } else {
        // Audit requests require observations which the local channel may not export.
        throw withheld();
      }
      const payload=JSON.stringify(input);
      if (sensitiveRoy(payload) || payload.length>40000) throw withheld();
      const result=await cloudTurn(call,state,{format,maxTokens:options.maxTokens,messages:[
        {role:'system',content:task+(duties ? '\nОтветственность в этом поручении\n'+duties+'\n' : '')+' Доступны только статусы действий текущего поручения. Содержание файлов и ответов редактора осталось локальным. Статус вызова не доказывает результат. Не выдумывай данные.'},
        {role:'user',content:payload},
      ]});
      if (!current()) throw invalid();
      const value=JSON.parse(result.text);
      if (toolArgumentsError(format,value,true)) throw invalid();
      return {...result,text:JSON.stringify(decode(value))};
    },
  };
  return Object.freeze(route);
}
