/**
 * Anthos flower-with-arrow brand mark (transparent SVG).
 * Matches the Anthos "Think in Streams" logo.
 */
export function AnthosLogo({
  className = "h-5 w-5",
  gold = false,
}: {
  className?: string;
  gold?: boolean;
}) {
  const gradId = gold ? "anthos-flower-gold" : "anthos-flower-blue";
  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={gradId} x1="32" y1="6" x2="32" y2="58" gradientUnits="userSpaceOnUse">
          {gold ? (
            <>
              <stop offset="0%" stopColor="#E6CFA0" />
              <stop offset="55%" stopColor="#C9A84C" />
              <stop offset="100%" stopColor="#8A6E2F" />
            </>
          ) : (
            <>
              <stop offset="0%" stopColor="#22B8CF" />
              <stop offset="55%" stopColor="#1971C2" />
              <stop offset="100%" stopColor="#0B4A9E" />
            </>
          )}
        </linearGradient>
      </defs>
      {/* Stem */}
      <path
        d="M32 58V42C32 33 38 26 48 19"
        stroke={`url(#${gradId})`}
        strokeWidth="4.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* Upward arrow head on right petal */}
      <path
        d="M41 18.5L49 18L48.5 26"
        stroke={`url(#${gradId})`}
        strokeWidth="4.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* Right outer petal curve */}
      <path
        d="M32 45C42 44 49 38 50 29"
        stroke={`url(#${gradId})`}
        strokeWidth="4"
        strokeLinecap="round"
      />
      {/* Center top petal */}
      <path
        d="M32 41C25 32 25 20 32 10C37 16 39 22 38 27"
        stroke={`url(#${gradId})`}
        strokeWidth="4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* Left petal */}
      <path
        d="M31 43C20 42 14 34 15 21C21 21 26 24 29 29"
        stroke={`url(#${gradId})`}
        strokeWidth="4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
