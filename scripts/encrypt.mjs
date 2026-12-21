#!/usr/bin/env node
// Шифрует CRM и очередь заданий для публичной статической версии «Пульса».
// Пароль берётся из переменной окружения PULSE_SITE_PASSWORD.
// Формат совместим с WebCrypto в браузере: PBKDF2-SHA256 + AES-256-GCM.
import { webcrypto } from 'node:crypto';
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import path from 'node:path';

const subtle = webcrypto.subtle;
const encoder = new TextEncoder();
const ITER = 210000;

const password = process.env.PULSE_SITE_PASSWORD || '';
if (!password) throw new Error('PULSE_SITE_PASSWORD is required');
const [crmPath, tasksPath] = process.argv.slice(2);
if (!crmPath || !tasksPath) throw new Error('usage: encrypt.mjs crm.json agent-tasks.json');

const outDir = process.env.PULSE_OUT_DIR || 'data';
await mkdir(outDir, { recursive: true });

let salt = webcrypto.getRandomValues(new Uint8Array(16));
try {
  const prior = JSON.parse(await readFile(path.join(outDir, 'kdf.json'), 'utf8'));
  if (prior && prior.v === 1 && prior.kdf === 'PBKDF2-SHA256' && prior.salt) {
    salt = new Uint8Array(Buffer.from(prior.salt, 'base64'));
  }
} catch (error) {
  // первого коммита ещё нет — соль создаётся заново
}
const base = await subtle.importKey('raw', encoder.encode(password), 'PBKDF2', false, ['deriveKey']);
const key = await subtle.deriveKey(
  { name: 'PBKDF2', salt, iterations: ITER, hash: 'SHA-256' },
  base, { name: 'AES-GCM', length: 256 }, false, ['encrypt']
);

async function encryptObject(value) {
  const iv = webcrypto.getRandomValues(new Uint8Array(12));
  const plain = encoder.encode(JSON.stringify(value));
  const table = await subtle.encrypt({ name: 'AES-GCM', iv }, key, plain);
  return {
    v: 1,
    kdf: 'PBKDF2-SHA256',
    iter: ITER,
    salt: Buffer.from(salt).toString('base64'),
    iv: Buffer.from(iv).toString('base64'),
    ct: Buffer.from(table).toString('base64')
  };
}

async function encryptFile(source, target) {
  const value = JSON.parse(await readFile(source, 'utf8'));
  if (source === crmPath) {
    const {publish}=await import('./team.mjs');
    await publish(value, JSON.parse(await readFile(tasksPath,'utf8')),outDir);
    const metrics = Object.fromEntries(value.all.filter(row => row.audience).map(row => [row.id, row.audience]));
    await writeFile(path.join(outDir,'audience.json'), JSON.stringify(metrics));
    for(const row of value.all) delete row.audience;
  }
  const payload = await encryptObject(value);
  await writeFile(target, JSON.stringify(payload));
  return value;
}

const crm = await encryptFile(crmPath, path.join(outDir, 'crm.enc.json'));
const tasks = await encryptFile(tasksPath, path.join(outDir, 'agent-tasks.enc.json'));
await writeFile(path.join(outDir, 'kdf.json'), JSON.stringify({
  v: 1, kdf: 'PBKDF2-SHA256', iter: ITER, salt: Buffer.from(salt).toString('base64')
}));
console.log('Encrypted:', crm.total, 'cards,', tasks.items?.length ?? 0, 'tasks');
