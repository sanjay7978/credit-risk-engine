import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';

import Dialog from '../src/design/components/Dialog';
import SegmentedControl from '../src/design/components/SegmentedControl';
import Slider from '../src/design/components/Slider';
import Stat from '../src/design/components/Stat';
import ToastProvider from '../src/design/components/ToastProvider';
import { useToast } from '../src/design/components/toastContext';
import DecisionHero from '../src/design/viz/DecisionHero';
import DriverChart from '../src/design/viz/DriverChart';
import PdBandBar from '../src/design/viz/PdBandBar';
import ScenarioDelta from '../src/design/viz/ScenarioDelta';
import { describeDriver, labelForFeature } from '../src/lib/featureLabels';
import { formatAmount, formatPct, formatPpDelta, formatThreshold } from '../src/lib/format';
import { bandForPd, pdAxisMax, pdAxisTicks, policyBands } from '../src/lib/policy';

const POLICY = { approve_threshold: 0.1, review_threshold: 0.2 };

function mockReducedMotion(matches) {
  vi.stubGlobal('matchMedia', (query) => ({
    matches: query.includes('prefers-reduced-motion') ? matches : false,
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
}

describe('policy helpers (mirror src/decision.py band rule)', () => {
  it('maps PD to bands with the same boundary semantics as the backend', () => {
    expect(bandForPd(0.0999, POLICY).decision).toBe('APPROVE');
    expect(bandForPd(0.1, POLICY).decision).toBe('MANUAL_REVIEW');
    expect(bandForPd(0.1999, POLICY).decision).toBe('MANUAL_REVIEW');
    expect(bandForPd(0.2, POLICY).decision).toBe('REJECT');
    expect(bandForPd(1, POLICY).decision).toBe('REJECT');
  });

  it('builds band rules from the thresholds it is given', () => {
    const rules = policyBands({ approve_threshold: 0.05, review_threshold: 0.3 }).map((b) => b.rule);
    expect(rules).toEqual(['PD < 5%', '5% ≤ PD < 30%', 'PD ≥ 30%']);
  });

  it('zooms the axis to at least 30% but always includes plotted values', () => {
    expect(pdAxisMax(POLICY, [0.1543])).toBe(0.3);
    expect(pdAxisMax(POLICY, [0.492])).toBe(0.6);
    expect(pdAxisMax({ approve_threshold: 0.05, review_threshold: 0.3 }, [0.1])).toBe(0.45);
    expect(pdAxisTicks(0.3)).toEqual([0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3]);
  });
});

describe('formatting', () => {
  it('is currency-neutral and sign-explicit', () => {
    expect(formatAmount(123456.5)).toBe('123,457');
    expect(formatPct(0.1543)).toBe('15.43%');
    expect(formatThreshold(0.1)).toBe('10%');
    expect(formatThreshold(0.125)).toBe('12.5%');
    expect(formatPpDelta(0.0921 - 0.1543)).toBe('−6.22 pp');
    expect(formatPpDelta(0.0085)).toBe('+0.85 pp');
  });
});

describe('describeDriver: never fabricate an applicant value', () => {
  const applicant = {
    AMT_GOODS_PRICE: 405000,
    OWN_CAR_AGE: null,
    NAME_INCOME_TYPE: 'Pensioner',
    FLAG_OWN_CAR: 'Y',
    ORGANIZATION_TYPE: 'Business Entity Type 3',
    FLAG_PHONE: 1,
  };
  const code = (feature, shap_value = 0.1) => ({ feature, shap_value, direction: shap_value > 0 ? 'increases_risk' : 'decreases_risk' });

  it('shows the submitted value for a direct applicant input', () => {
    expect(describeDriver(code('AMT_GOODS_PRICE'), applicant)).toMatchObject({ kind: 'raw', label: 'Goods price', value: '405,000' });
    expect(describeDriver(code('FLAG_PHONE'), applicant)).toMatchObject({ kind: 'raw', value: 'Yes' });
  });

  it('does not invent a value when the input was not provided', () => {
    expect(describeDriver(code('OWN_CAR_AGE'), applicant)).toMatchObject({ kind: 'raw', value: null, valueNote: 'Not provided (imputed by the model)' });
  });

  it('tags engineered features as derived and shows no value', () => {
    expect(describeDriver(code('credit_to_income'), applicant)).toMatchObject({ kind: 'derived', label: 'Credit-to-income ratio', value: null });
  });

  it('reports whether a one-hot category matches the applicant, without substituting it', () => {
    const mismatch = describeDriver(code('NAME_INCOME_TYPE_Working', -0.08), applicant);
    expect(mismatch).toMatchObject({ kind: 'category', indicatorCategory: 'Working', applicantCategory: 'Pensioner', matches: false, value: null });

    expect(describeDriver(code('ORGANIZATION_TYPE_Business Entity Type 3'), applicant)).toMatchObject({ matches: true, indicatorCategory: 'Business Entity Type 3' });
    expect(describeDriver(code('FLAG_OWN_CAR_Y'), applicant)).toMatchObject({ label: 'Owns a car', indicatorCategory: 'Yes', matches: true });
    expect(describeDriver(code('OCCUPATION_TYPE_Laborers'), applicant)).toMatchObject({ matches: null, applicantCategory: null });
  });

  it('falls back to the technical name for unknown features', () => {
    expect(describeDriver(code('SOMETHING_NEW'), applicant)).toMatchObject({ kind: 'unmapped', label: 'SOMETHING_NEW', value: null });
    expect(labelForFeature('AMT_ANNUITY')).toBe('Monthly loan repayment');
  });
});

describe('PdBandBar', () => {
  it('derives band labels from the supplied thresholds, not hard-coded values', () => {
    render(<PdBandBar pd={0.1543} thresholds={{ approve_threshold: 0.05, review_threshold: 0.3 }} policyVersion="alt_policy" />);
    expect(screen.getByText('PD < 5%')).toBeInTheDocument();
    expect(screen.getByText('5% ≤ PD < 30%')).toBeInTheDocument();
    expect(screen.queryByText('PD < 10%')).toBeNull();
    expect(
      screen.getByText('Calibrated PD 15.43% falls in the manual review band (5% ≤ PD < 30%) under alt_policy.'),
    ).toBeInTheDocument();
  });

  it('labels a truncated axis', () => {
    render(<PdBandBar pd={0.1543} thresholds={POLICY} />);
    expect(screen.getByText('Axis shows 0–30%; the reject band continues to 100%.')).toBeInTheDocument();
  });
});

describe('DriverChart', () => {
  const codes = [
    { feature: 'goods_to_credit', direction: 'decreases_risk', shap_value: -0.0745 },
    { feature: 'employment_years', direction: 'increases_risk', shap_value: 0.2399 },
    { feature: 'NAME_INCOME_TYPE_Working', direction: 'increases_risk', shap_value: 0.0772 },
    { feature: 'AMT_GOODS_PRICE', direction: 'increases_risk', shap_value: 0.2279 },
  ];

  it('orders by magnitude and applies the value rules', () => {
    render(<DriverChart codes={codes} applicant={{ AMT_GOODS_PRICE: 405000, NAME_INCOME_TYPE: 'Pensioner' }} />);
    const items = within(screen.getByRole('list')).getAllByRole('listitem');
    expect(items.map((li) => li.querySelector('.ds-driver__name').textContent)).toEqual([
      'Employment length', 'Goods price', 'Income type', 'Goods-to-credit ratio',
    ]);
    expect(within(items[0]).getByText('Derived')).toBeInTheDocument();
    expect(within(items[0]).queryByText(/Applicant value/)).toBeNull();
    expect(within(items[1]).getByText('405,000')).toBeInTheDocument();
    expect(within(items[2]).getByText('Category: Working')).toBeInTheDocument();
    expect(within(items[2]).getByText('Applicant: Pensioner')).toBeInTheDocument();
    expect(screen.queryByText('+0.240')).toBeNull();
  });

  it('shows log-odds numbers only in technical mode', () => {
    render(<DriverChart codes={codes} applicant={{}} showTechnical />);
    expect(screen.getByText('+0.240')).toBeInTheDocument();
    expect(screen.getByText('+0.228')).toBeInTheDocument();
    // -0.0745 sits on a binary rounding edge; only the sign and leading digits matter here.
    expect(screen.getByText(/^−0\.07\d$/)).toBeInTheDocument();
  });
});

describe('Stat', () => {
  it('renders the final value immediately under prefers-reduced-motion', () => {
    mockReducedMotion(true);
    render(<Stat label="Calibrated PD" value={0.1543} format={(v) => formatPct(v)} />);
    const [animated] = screen.getAllByText('15.43%');
    expect(animated).toBeInTheDocument();
    expect(screen.getAllByText('15.43%')).toHaveLength(2);
  });
});

describe('SegmentedControl', () => {
  function Harness() {
    const [value, setValue] = useState('a');
    return (
      <SegmentedControl
        label="Choice"
        value={value}
        onChange={setValue}
        options={[{ value: 'a', label: 'Alpha' }, { value: 'b', label: 'Beta' }, { value: 'c', label: 'Gamma' }]}
      />
    );
  }

  it('is a radio group with a roving tabindex and arrow-key selection', async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const radios = screen.getAllByRole('radio');
    expect(radios.map((r) => r.tabIndex)).toEqual([0, -1, -1]);

    radios[0].focus();
    await user.keyboard('{ArrowRight}');
    expect(screen.getByRole('radio', { name: 'Beta' })).toHaveAttribute('aria-checked', 'true');
    expect(screen.getByRole('radio', { name: 'Beta' })).toHaveFocus();

    await user.keyboard('{ArrowLeft}{ArrowLeft}');
    expect(screen.getByRole('radio', { name: 'Gamma' })).toHaveAttribute('aria-checked', 'true');
  });
});

describe('Slider', () => {
  it('keeps an off-grid value exact instead of letting the native range snap it', () => {
    render(<Slider label="Credit amount" value={452250} min={100000} max={800000} step={5000} onChange={() => {}} format={formatAmount} />);
    const range = screen.getByRole('slider', { name: 'Credit amount' });
    expect(range).toHaveValue('452250');
    expect(range).toHaveAttribute('aria-valuetext', '452,250');
    expect(range).toHaveAttribute('step', '5000');
    // jsdom does not snap range values, so assert the grid itself: 452,250 - 70 * 5,000.
    // Browsers snap to min + k*step; with this min the value is on-grid and stays exact.
    expect(range).toHaveAttribute('min', '102250');
  });
});

describe('Dialog', () => {
  function Harness({ onClose }) {
    const [open, setOpen] = useState(false);
    return (
      <>
        <button type="button" onClick={() => setOpen(true)}>Open</button>
        <Dialog open={open} onClose={() => { setOpen(false); onClose(); }} title="Discard changes?" description="Inputs reset.">
          <p>Body</p>
        </Dialog>
      </>
    );
  }

  it('is labelled, closes via its close button, and returns focus to the opener', async () => {
    const onClose = vi.fn();
    const user = userEvent.setup();
    render(<Harness onClose={onClose} />);
    const opener = screen.getByRole('button', { name: 'Open' });
    await user.click(opener);

    const dialog = document.querySelector('dialog');
    expect(dialog).toHaveAttribute('open');
    expect(dialog).toHaveAccessibleName('Discard changes?');
    expect(dialog).toHaveAccessibleDescription('Inputs reset.');

    await user.click(screen.getByRole('button', { name: 'Close dialog', hidden: true }));
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(dialog).not.toHaveAttribute('open');
    expect(opener).toHaveFocus();
  });
});

describe('ToastProvider', () => {
  function Trigger() {
    const notify = useToast();
    return <button type="button" onClick={() => notify({ title: 'Decision not recorded', tone: 'error' })}>Notify</button>;
  }

  it('announces notifications in a polite live region', async () => {
    const user = userEvent.setup();
    render(<ToastProvider><Trigger /></ToastProvider>);
    await user.click(screen.getByRole('button', { name: 'Notify' }));
    const region = screen.getByRole('status', { name: 'Notifications' });
    expect(region).toHaveAttribute('aria-live', 'polite');
    expect(within(region).getByText('Decision not recorded')).toBeInTheDocument();
  });
});

describe('ScenarioDelta', () => {
  it('calls out a crossed threshold and the decision change', () => {
    mockReducedMotion(true);
    render(
      <ScenarioDelta
        baseline={{ pd: 0.1543, decision: 'MANUAL_REVIEW' }}
        scenario={{ pd: 0.0921, decision: 'APPROVE' }}
        thresholds={POLICY}
        changes={[{ feature: 'AMT_ANNUITY', original_value: 24750, new_value: 12375, pct_change: -50 }]}
      />,
    );
    const note = screen.getByRole('note');
    expect(note).toHaveTextContent('Crosses the 10% approve threshold: Manual review → Approve');
    expect(screen.getByText('Change in calibrated PD: −6.22 pp')).toBeInTheDocument();
    expect(screen.getByRole('rowheader', { name: 'Monthly loan repayment' })).toBeInTheDocument();
    expect(screen.getByText('−50.0%')).toBeInTheDocument();
  });

  it('says so when no threshold is crossed', () => {
    mockReducedMotion(true);
    render(
      <ScenarioDelta baseline={{ pd: 0.1543, decision: 'MANUAL_REVIEW' }} scenario={{ pd: 0.1458, decision: 'MANUAL_REVIEW' }} thresholds={POLICY} />,
    );
    expect(screen.getByRole('note')).toHaveTextContent('No policy threshold crossed. Decision stays Manual review.');
  });
});

describe('DecisionHero', () => {
  it('shows the API decision, the calibrated PD and the band that produced it, separately from risk category', () => {
    mockReducedMotion(true);
    render(<DecisionHero decision="MANUAL_REVIEW" riskCategory="MEDIUM" pd={0.1543} thresholds={POLICY} policyVersion="illustrative_policy_v1" />);
    expect(screen.getByText('Manual review')).toBeInTheDocument();
    expect(screen.getByText('MEDIUM')).toBeInTheDocument();
    expect(screen.getByText(/within the manual review band \(10%–20%\)/)).toBeInTheDocument();
  });
});
