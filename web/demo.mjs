import {displayFilename,validateConfiguredFiles} from './config.mjs';
import {message,resolveLocale} from './i18n.mjs';
const drop=document.querySelector('#drop'),results=document.querySelector('#results');
const limit=document.querySelector('#limit'),picker=document.querySelector('#files');
const language=document.querySelector('#locale'),enabled=document.querySelector('#enabled');
const strict=document.querySelector('#strict-filenames');
let selected=[];
function render(files=selected) {
  selected=Array.from(files);results.replaceChildren();
  const locale=resolveLocale(language.value);
  document.documentElement.lang=locale;document.documentElement.dir=locale==='ar'?'rtl':'ltr';
  for(const el of document.querySelectorAll('[data-msg]')) el.textContent=message(el.dataset.msg,locale);
  function add(file,text,cls) {
    const li=document.createElement('li');li.className=cls;
    if(file){const name=document.createElement('bdi');name.textContent=displayFilename(file.name);li.append(name,document.createTextNode(' — '));}
    li.append(document.createTextNode(text));results.append(li);
    return li;
  }
  if (!limit.validity.valid) {
    add(null,message('INVALID_LIMIT',locale),'bad').id='limit-error';
    limit.setAttribute('aria-invalid','true');
    limit.setAttribute('aria-describedby','limit-error');
    return;
  }
  limit.removeAttribute('aria-invalid');
  limit.removeAttribute('aria-describedby');
  const policy={max_upload_mb:limit.valueAsNumber,locale,filename_unicode_policy:strict.checked?'strict':'compatible',modules:{ui_limiter:enabled.checked}};
  const r=validateConfiguredFiles(selected,policy);
  for(const f of r.accepted) add(f,message(r.checked?'ACCEPTED':'UNCHECKED',locale),r.checked?'ok':'');
  for(const {file,code} of r.rejected) add(file,message(code,locale,{limit:policy.max_upload_mb}),'bad');
}
document.querySelector('#choose-files').addEventListener('click',()=>picker.click());
picker.addEventListener('change',()=>render(picker.files));
for(const el of [limit,language,enabled,strict]) el.addEventListener('input',()=>render());
for(const type of ['dragenter','dragover']) drop.addEventListener(type,e=>{e.preventDefault();drop.classList.add('active');});
drop.addEventListener('dragleave',()=>drop.classList.remove('active'));
drop.addEventListener('drop',e=>{e.preventDefault();drop.classList.remove('active');render(e.dataTransfer.files);});
window.addEventListener('dragover',e=>e.preventDefault());window.addEventListener('drop',e=>e.preventDefault());
render();
