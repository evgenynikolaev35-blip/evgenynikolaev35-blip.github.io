import {webcrypto as wc} from "node:crypto";
import {writeFile,readFile} from "node:fs/promises";
import path from "node:path";
const subtle=wc.subtle;
export async function publish(crm,tasks,out){
  const key=await subtle.generateKey({name:'AES-GCM',length:256},true,['encrypt']);
  const pub=await subtle.importKey('spki',Buffer.from((await readFile(new URL('./team-public.txt',import.meta.url),'utf8')).trim(),'base64'),{name:'RSA-OAEP',hash:'SHA-256'},false,['wrapKey']);
  const ek=await subtle.wrapKey('raw',key,pub,'RSA-OAEP');
  const iv=wc.getRandomValues(new Uint8Array(12));
  const content=await subtle.encrypt({name:'AES-GCM',iv},key,new TextEncoder().encode(JSON.stringify({crm,tasks})));
  await writeFile(path.join(out,'team.bin'),Buffer.concat([Buffer.from(ek),iv,Buffer.from(content)]));
}
