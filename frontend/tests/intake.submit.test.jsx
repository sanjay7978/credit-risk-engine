/**
 * Regression test for B3: clicking Continue on the last form step must not submit the assessment.
 *
 * Continue and "Run assessment" sit in the same footer slot. If React reuses one <button> for both,
 * the click that advances to Review flips its type to "submit" mid-click and the browser submits the form.
 */
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { flushSync } from 'react-dom';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import * as client from '../src/api/client';
import IntakePage from '../src/pages/IntakePage';

/**
 * A real click runs microtasks after each listener, so React commits the click's state update before
 * the button's default action (submitting its form). jsdom dispatches the click from script, where
 * the microtasks wait until after the default action. Flushing React's pending updates from a
 * listener that runs after React's own puts the commit back where the browser has it.
 */
function commitBeforeDefaultAction(event) {
  if (event.target instanceof HTMLButtonElement) flushSync(() => {});
}

describe('Intake form submission', () => {
  afterEach(() => {
    window.removeEventListener('click', commitBeforeDefaultAction);
    vi.restoreAllMocks();
  });

  it('only runs the assessment from the Review step', async () => {
    // Never resolves, so the page stays on Review after submitting.
    const assess = vi.spyOn(client, 'assess').mockImplementation(() => new Promise(() => {}));
    window.addEventListener('click', commitBeforeDefaultAction);
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={['/assess']}>
        <IntakePage />
      </MemoryRouter>,
    );

    for (let i = 0; i < 4; i += 1) {
      await user.click(screen.getByRole('button', { name: 'Continue' }));
    }

    expect(screen.getByText('These are the exact inputs sent to the model.')).toBeInTheDocument();
    expect(assess).not.toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: 'Run assessment' }));
    expect(assess).toHaveBeenCalledTimes(1);
  });
});
