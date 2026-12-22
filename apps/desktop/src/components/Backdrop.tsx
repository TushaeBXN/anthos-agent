/**
 * Clean Anthos Desktop backdrop — deep obsidian canvas (`#080A0F`) with a
 * subtle top-left Anthos gold ambient glow, matching https://tushaebxn.github.io/anthos/.
 */
export function Backdrop() {
  return (
    <>
      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 -z-10"
        style={{ backgroundColor: "var(--ui-bg-chrome, #080A0F)" }}
      />
      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 -z-10"
        style={{
          background:
            "radial-gradient(ellipse 65% 45% at 15% 0%, rgba(201, 168, 76, 0.14), transparent 70%)",
        }}
      />
    </>
  );
}
