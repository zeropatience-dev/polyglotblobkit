import {validateFiles} from './upload-limiter.mjs';
const defaults = Object.freeze({ui_limiter:true,backend_limiter:true,legacy_support:true});
function checkObject(value,allowed) {
  if (!value || typeof value !== 'object' || Array.isArray(value) || Object.keys(value).some(k=>!allowed.includes(k))) throw new TypeError('Invalid configuration fields');
}
export function parseConfig(data={}) {
  checkObject(data,['version','max_upload_mb','locale','modules','filename_unicode_policy']);
  const {version=1,max_upload_mb=50,locale='en',modules={},filename_unicode_policy='compatible'}=data;
  if (version!==1) throw new RangeError('Unsupported configuration version');
  validateFiles([],max_upload_mb);
  if (typeof locale!=='string' || !locale.trim()) throw new TypeError('Invalid locale');
  if (!['compatible', 'strict'].includes(filename_unicode_policy)) throw new TypeError('Invalid filename Unicode policy');
  checkObject(modules,Object.keys(defaults));
  const flags={...defaults,...modules};
  if (Object.values(flags).some(v=>typeof v!=='boolean')) throw new TypeError('Module flags must be booleans');
  return Object.freeze({version,max_upload_mb,locale,modules:Object.freeze(flags),filename_unicode_policy});
}
const explicitBidi = /[\u202a-\u202e\u2066-\u2069]/u;
const invalidFilename = /[\/\\\u0000-\u001f\u007f-\u009f\ud800-\udfff]/u;
const displayControls = /[\u0000-\u001f\u007f-\u009f\u061c\u200b\u200e\u200f\u2028-\u202e\u2066-\u2069\ufeff]/gu;

export function displayFilename(name) {
  return name.replace(displayControls, character =>
    `\\u{${character.codePointAt(0).toString(16).toUpperCase().padStart(4, '0')}}`);
}

function strictFilenameError(name) {
  if (typeof name !== 'string' || !name || name === '.' || name === '..' ||
      invalidFilename.test(name) || new TextEncoder().encode(name).length > 1024) {
    return 'INVALID_FILENAME';
  }
  return explicitBidi.test(name) ? 'UNSAFE_UNICODE_FILENAME' : null;
}

export function validateConfiguredFiles(files, data={}) {
  const config=parseConfig(data);
  const input=Array.from(files);
  const result=validateFiles(input,config.max_upload_mb);
  if (config.filename_unicode_policy === 'strict') {
    const {maxBytes} = result;
    const checked = config.modules.ui_limiter;
    const accepted = [], rejected = [];
    for (const file of input) {
      const code = strictFilenameError(file.name) || (checked && file.size > maxBytes ? 'UPLOAD_TOO_LARGE' : null);
      if (code) rejected.push({file, maxBytes, code});
      else accepted.push(file);
    }
    return {accepted, rejected, maxBytes, checked};
  }
  if (config.modules.ui_limiter) return {...result,checked:true};
  // Preserve input order even when the size check is disabled.
  return {accepted:input,rejected:[],maxBytes:result.maxBytes,checked:false};
}
