/** /mlops/champion returns a registry record, or a filesystem fallback when the registry has no champion. */
export function normalizeChampion(raw) {
  if (raw?.status === 'champion_active_unregistered_db') {
    return { source: 'filesystem', bundleId: raw.bundle_id, bundleHash: raw.bundle_hash, manifest: raw.manifest ?? {}, registry: null, gates: raw.gate_evaluation_results ?? null };
  }
  return {
    source: 'registry',
    bundleId: raw.bundle_id,
    bundleHash: raw.bundle_hash,
    manifest: raw.manifest_metadata ?? {},
    registry: raw,
    gates: raw.gate_evaluation_results ?? null,
  };
}
