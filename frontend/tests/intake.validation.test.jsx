/**
 * Intake form limits: children must fit in the household, and amounts have the API's upper caps.
 */
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';

import IntakePage from '../src/pages/IntakePage';
import { MAX_INCOME, validateStep } from '../src/lib/applicantInputs';

function renderIntake() {
  return render(
    <MemoryRouter initialEntries={['/assess']}>
      <IntakePage />
    </MemoryRouter>,
  );
}

describe('Intake form limits', () => {
  it('blocks Continue when there are as many children as household members', async () => {
    const user = userEvent.setup();
    renderIntake();

    const household = screen.getByLabelText('Household size');
    const children = screen.getByLabelText('Children');
    await user.clear(household);
    await user.type(household, '1');
    await user.clear(children);
    await user.type(children, '5');
    await user.click(screen.getByRole('button', { name: 'Continue' }));

    expect(children).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByText("Children can't be more than household size minus one.")).toBeInTheDocument();

    await user.clear(children);
    await user.type(children, '0');
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    expect(screen.getByLabelText('Annual income')).toBeInTheDocument();
  });

  it('caps the amount fields and refuses a larger income', async () => {
    const user = userEvent.setup();
    renderIntake();
    await user.click(screen.getByRole('button', { name: 'Continue' }));

    const income = screen.getByLabelText('Annual income');
    expect(income).toHaveAttribute('max', String(MAX_INCOME));
    await user.clear(income);
    await user.type(income, String(MAX_INCOME + 1));
    await user.click(screen.getByRole('button', { name: 'Continue' }));

    expect(income).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByText("Annual income can't be more than 100,000,000.")).toBeInTheDocument();
  });

  it('validateStep applies the same caps to credit, annuity, goods price and employment', () => {
    expect(validateStep(3, { NAME_CONTRACT_TYPE: 'Cash loans', AMT_CREDIT: 100_000_001, AMT_ANNUITY: 10_000_001, AMT_GOODS_PRICE: 100_000_001 })).toEqual({
      AMT_CREDIT: "Requested loan amount can't be more than 100,000,000.",
      AMT_ANNUITY: "Monthly loan repayment can't be more than 10,000,000.",
      AMT_GOODS_PRICE: "Price of goods can't be more than 100,000,000.",
    });
    expect(validateStep(2, { AMT_INCOME_TOTAL: 1, NAME_INCOME_TYPE: 'Working', DAYS_EMPLOYED: -20001 }).DAYS_EMPLOYED).toMatch(/54 years/);
    expect(validateStep(2, { AMT_INCOME_TOTAL: 1, NAME_INCOME_TYPE: 'Working', DAYS_EMPLOYED: 365243 })).toEqual({});
  });
});
