/** Product mark: three bars of rising height for the approve / review / reject bands. */
export default function Mark({ size = 22 }) {
  return (
    <svg className="app-mark" width={size} height={size} viewBox="0 0 22 22" aria-hidden="true">
      <rect x="2" y="12" width="4.5" height="8" rx="1" />
      <rect x="8.75" y="7" width="4.5" height="13" rx="1" />
      <rect x="15.5" y="2" width="4.5" height="18" rx="1" />
    </svg>
  );
}
