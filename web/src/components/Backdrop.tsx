/**
 * Clean Anthos dashboard backdrop — deep obsidian canvas (`--background-base`)
 * with a subtle top-left Anthos gold ambient glow (`--warm-glow`), matching
 * https://tushaebxn.github.io/anthos/.
 */
export function Backdrop() {
  return (
    <>
      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 z-0"
        style={{
          backgroundColor: "var(--background-base, #080A0F)",
        }}
      />
      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 z-0"
        style={{
          background:
            "radial-gradient(ellipse 65% 45% at 15% 0%, var(--warm-glow, rgba(201, 168, 76, 0.14)), transparent 70%)",
        }}
      />
    </>
  );
}
