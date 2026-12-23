import Card from '../../design/components/Card';
import { topDrivers } from './drivers';

/** The few biggest factors behind the estimate, on the first screen. Nothing when none are recorded. */
export default function TopReasons({ decision, reasonCodes, applicant }) {
  const lowered = decision === 'APPROVE';
  const drivers = topDrivers(reasonCodes, applicant, { lowered });
  if (!drivers.length) return null;
  const count = drivers.length === 1 ? 'Top reason' : `Top ${drivers.length} reasons`;
  return (
    <Card as="section" className="top-reasons" title={`${count} the estimate is this ${lowered ? 'low' : 'high'}`}>
      <ol className="top-reasons__list">
        {drivers.map((driver) => {
          const value = driver.value ?? driver.valueNote ?? driver.applicantCategory;
          return (
            <li key={driver.feature}>
              <span className="top-reasons__label">{driver.label}</span>
              {value && <span className="top-reasons__value">{value}</span>}
            </li>
          );
        })}
      </ol>
      <p className="top-reasons__note">These describe how the model scored this application, not causes.</p>
    </Card>
  );
}
