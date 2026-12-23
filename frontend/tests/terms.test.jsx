import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import TermNote from '../src/design/components/TermNote';
import ChallengerPage from '../src/pages/ChallengerPage';

const metrics = (withHistory) => ({
  champion_v1: { roc_auc: 0.6813, mean_pd: 0.08, observed_rate: 0.08 },
  ...(withHistory ? { challenger_v2_with_history: { roc_auc: 0.7311, mean_pd: 0.08, observed_rate: 0.08 } } : {}),
  challenger_v2_history_not_provided: { roc_auc: 0.681, mean_pd: 0.08, observed_rate: 0.08 },
});

function serve(offline) {
  const body = { enabled: true, status: 'no_scores', live: null, offline,
    challenger: { bundle_id: 'challenger-v2.0.0', bundle_hash: 'a'.repeat(64), model_version: 'm', feature_pipeline_version: 'f' } };
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })));
  render(<MemoryRouter><ChallengerPage /></MemoryRouter>);
}

afterEach(() => vi.unstubAllGlobals());

describe('plain-English terms', () => {
  it('explains each term in one line', () => {
    render(<TermNote terms={['PD', 'SHAP', 'PSI', 'AUC']} />);
    for (const name of [/^PD/, /^SHAP/, /^PSI/, /^AUC/]) expect(screen.getByText(name)).toBeInTheDocument();
  });
});

describe('why the challenger is not serving', () => {
  it('states the served AUCs and the condition for a switch', async () => {
    serve({ metrics: metrics(true) });
    const card = await screen.findByRole('region', { name: 'Why the challenger is not serving' });
    expect(card).toHaveTextContent('AUC 0.731, against 0.681 for the champion');
    expect(card).toHaveTextContent(/until its agreement on live cases and real repayment outcomes support a switch/);
    expect(card).toHaveTextContent('0.5 is guessing');
  });

  it('says nothing when the metrics are missing', async () => {
    serve({ metrics: metrics(false) });
    await screen.findByText('No shadow scores yet', { selector: '.ds-alert__title, .ds-alert__title *' });
    expect(screen.queryByRole('region', { name: 'Why the challenger is not serving' })).toBeNull();
  });
});
