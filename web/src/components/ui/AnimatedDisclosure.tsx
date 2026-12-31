import { AnimatePresence, motion, useIsPresent, useReducedMotion } from "framer-motion";
import { useLayoutEffect, useRef, type ReactNode } from "react";
import { DUR, EASE } from "../../motion/tokens";

function DisclosureBody({ children, className }: { children: ReactNode; className?: string }) {
  const reduce = useReducedMotion();
  const present = useIsPresent();
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (ref.current) ref.current.inert = !present;
  }, [present]);
  return <motion.div
    ref={ref}
    data-disclosure-body=""
    aria-hidden={present ? undefined : true}
    initial={{ height: 0, opacity: 0 }}
    animate={{ height: "auto", opacity: 1 }}
    exit={{ height: 0, opacity: 0 }}
    transition={{ duration: reduce ? 0 : DUR.base, ease: EASE }}
    className={"overflow-hidden " + (className || "")}
    style={{ pointerEvents: present ? undefined : "none" }}
  >{children}</motion.div>;
}

/** In-flow expansion/collapse; animate the block, not every input or keystroke. */
export default function AnimatedDisclosure({ open, children, className }: {
  open: boolean; children: ReactNode; className?: string;
}) {
  return <AnimatePresence initial={false}>
    {open && <DisclosureBody key="disclosure" className={className}>{children}</DisclosureBody>}
  </AnimatePresence>;
}
