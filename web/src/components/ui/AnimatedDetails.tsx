import { useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";
import AnimatedDisclosure from "./AnimatedDisclosure";

/** Small expandable records use a real button and the shared in-flow disclosure. */
export default function AnimatedDetails({ title, children, className }: {
  title: ReactNode; children: ReactNode; className?: string;
}) {
  const [open,setOpen] = useState(false);
  return <div className={className}>
    <button type="button" aria-expanded={open} onClick={()=>setOpen(!open)}
      className="flex w-full items-start justify-between gap-2 rounded-lg text-left text-xs text-muted transition hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent">
      <span className="min-w-0 flex-1">{title}</span>
      <ChevronDown size={14} aria-hidden className={"shrink-0 transition-transform motion-reduce:transition-none "+(open?"rotate-180":"")}/>
    </button>
    <AnimatedDisclosure open={open}>{children}</AnimatedDisclosure>
  </div>;
}
