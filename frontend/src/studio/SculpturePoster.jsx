import { sculptureSummary } from './sculpture';

/**
 * Still of the crystal sculpture for reduced motion, browsers without WebGL, and while the 3D
 * chunk loads. The alt text summarizes the same data the 3D scene draws.
 */
export default function SculpturePoster({ data }) {
  if (!data) return <div className="sculpture__still sculpture__still--empty" aria-hidden="true" />;
  return <div className="sculpture__still" role="img" aria-label={sculptureSummary(data.meta)} />;
}
