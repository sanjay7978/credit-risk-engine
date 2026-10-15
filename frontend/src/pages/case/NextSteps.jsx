import Card from '../../design/components/Card';
import { describeDriver } from '../../lib/featureLabels';
import { formatThreshold } from '../../lib/format';
import { flipInputs, reachableText } from '../../lib/uncertainty';
import { onSectionLinkClick } from '../../lib/scroll';

function adverseDrivers(reasonCodes, applicant, limit = 3) {
  return reasonCodes
    .map((code) => describeDriver(code, applicant))
    .filter((driver) => driver.contribution > 0)
    .sort((a, b) => b.contribution - a.contribution)
    .slice(0, limit);
}

function DriverLine({ driver }) {
  let detail = null;
  if (driver.kind === 'raw') detail = driver.value ?? driver.valueNote;
  if (driver.kind === 'derived') detail = 'derived from the submitted inputs';
  if (driver.kind === 'category') {
    detail = driver.matches === false
      ? `indicator “${driver.indicatorCategory}”; applicant is ${driver.applicantCategory}`
      : `category ${driver.indicatorCategory}`;
  }
  return (
    <li>
      <span className="next__driver">{driver.label}</span>
      {detail && <span className="next__detail"> — {detail}</span>}
    </li>
  );
}

/**
 * "What should the reviewer do next?" Built only from the recorded decision, the policy
 * thresholds returned by the API, and the recorded attributions. Shown until a reviewer
 * decision is recorded.
 */
function AmbiguityNote({ uncertainty }) {
  if (!uncertainty?.band_ambiguous) return null;
  const inputs = flipInputs(uncertainty);
  return (
    <p className="next__ambiguity">
      Close to a policy threshold: this case could land in {reachableText(uncertainty)}.{inputs ? ` Check the ${inputs} first.` : ''} <a href="#decision-stability" onClick={onSectionLinkClick}>See the range</a>.
    </p>
  );
}

export default function NextSteps({ decision, reasonCodes, applicant, thresholds, uncertainty }) {
  const drivers = adverseDrivers(reasonCodes, applicant);
  const approve = thresholds ? formatThreshold(thresholds.approve_threshold) : null;
  const review = thresholds ? formatThreshold(thresholds.review_threshold) : null;

  if (decision === 'MANUAL_REVIEW') {
    return (
      <Card as="section" className="next next--review" eyebrow="Next step" title="Route to an underwriter">
        <p className="next__lead">
          {approve && review
            ? `The PD is between the ${approve} approve and ${review} review thresholds, so the policy requires a human decision.`
            : 'The policy requires a human decision for this case.'}
        </p>
        <AmbiguityNote uncertainty={uncertainty} />
        {drivers.length > 0 && (
          <>
            <p className="next__label">Check the inputs behind the strongest adverse factors</p>
            <ul className="next__list">{drivers.map((d) => <DriverLine key={d.feature} driver={d} />)}</ul>
          </>
        )}
        <p className="next__label">Then</p>
        <ul className="next__list next__list--plain">
          <li><a href="#scenario-lab" onClick={onSectionLinkClick}>Compare model-based scenarios</a> to see which changes move the estimate across a threshold.</li>
          <li><a href="#review" onClick={onSectionLinkClick}>Record the underwriter’s decision</a> with the reason and a note. The model assessment stays unchanged.</li>
        </ul>
      </Card>
    );
  }

  if (decision === 'REJECT') {
    return (
      <Card as="section" className="next next--reject" eyebrow="Next step" title="Decline under policy">
        <p className="next__lead">
          {review ? `The PD is at or above the ${review} review threshold.` : 'The PD falls in the policy’s reject band.'}
        </p>
        <AmbiguityNote uncertainty={uncertainty} />
        {drivers.length > 0 && (
          <>
            <p className="next__label">Largest adverse model factors</p>
            <ul className="next__list">{drivers.map((d) => <DriverLine key={d.feature} driver={d} />)}</ul>
          </>
        )}
        <p className="next__caveat">
          These are model attributions, not causes. <a href="#reasons" onClick={onSectionLinkClick}>Principal reasons</a> lists the statements that may be given to the applicant.
        </p>
      </Card>
    );
  }

  return (
    <Card as="section" className="next next--approve" eyebrow="Next step" title="Approve under policy">
      <p className="next__lead">
        {approve ? `The PD is below the ${approve} approve threshold. The policy does not require manual review.` : 'The PD falls in the policy’s approve band.'}
      </p>
      <AmbiguityNote uncertainty={uncertainty} />
      {drivers.length > 0 && (
        <>
          <p className="next__label">Largest adverse factor, for context</p>
          <ul className="next__list"><DriverLine driver={drivers[0]} /></ul>
        </>
      )}
    </Card>
  );
}
