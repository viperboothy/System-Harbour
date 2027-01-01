// Local file handling only. Importing this module does not start a browser.
'use strict';
const fs=require('node:fs');
const path=require('node:path');

function captureWriter(parent){
 if(!parent)return null;
 const root=fs.realpathSync(path.join(__dirname,'..'));
 const info=fs.lstatSync(parent);
 const dest=fs.realpathSync(parent);
 const relative=path.relative(root,dest);
 if(!info.isDirectory()||(info.mode&0o077)||info.uid!==process.getuid()||
    (relative!=='..'&&!relative.startsWith('..'+path.sep))){
  throw Error('Choose a private directory outside the checkout for demo captures.');
 }
 const run=fs.mkdtempSync(path.join(dest,'harbour-demo-'));
 return (name,data)=>{
  if(typeof name!=='string'||!/^[a-z][a-z0-9-]{0,62}$/.test(name))throw Error('Invalid demo capture name.');
  fs.writeFileSync(path.join(run,name+'.png'),data,{flag:'wx',mode:0o600});
 };
}

function safeMessage(text,...paths){
 let result=String(text).replace(/http:\/\/127\.0\.0\.1:\d+\/#[\w-]+/g,'[demo page]');
 for(const location of paths)if(location)result=result.replaceAll(location,'[private folder]');
 return result.slice(0,480);
}
module.exports={captureWriter,safeMessage};
