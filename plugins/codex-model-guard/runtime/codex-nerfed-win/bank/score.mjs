// Local stdin/stdout adapter. Only the numeric probe replies reach the scorer.
import { readFileSync } from 'node:fs';
import { analyzeGlobalOutputs } from './fingerprint-core.mjs';

const bank=JSON.parse(readFileSync(new URL('./unified_bank.json', import.meta.url), 'utf8'));
const outputs=JSON.parse(readFileSync(0,'utf8'));
if (!Array.isArray(outputs) || !outputs.length || outputs.length>3) throw Error('Invalid batch size');
const result=analyzeGlobalOutputs(outputs,bank);
result.bank_built_at=bank.built_at;
process.stdout.write(JSON.stringify(result));
