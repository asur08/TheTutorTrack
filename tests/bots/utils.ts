import fs from 'fs';
import path from 'path';

const statePath = path.join(__dirname, '../data/shared_state.json');

export function getSharedState() {
  if (!fs.existsSync(statePath)) {
    return {};
  }
  return JSON.parse(fs.readFileSync(statePath, 'utf8'));
}

export function readSharedState(key: string) {
  const state = getSharedState();
  return state[key];
}

export function updateSharedState(key: string, value: any) {
  const state = getSharedState();
  state[key] = value;
  fs.writeFileSync(statePath, JSON.stringify(state, null, 2));
  console.log(`[SharedState] Updated ${key}: ${value}`);
}
