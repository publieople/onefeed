import type { ReactNode } from "react";

/** Route-backed secondary navigation. Native buttons keep Tab/Enter keyboard access. */
export default function SectionTabs({tabs,value,onChange,label}:{
 tabs:{id:string;name:string;icon?:ReactNode;badge?:number}[];
 value:string;onChange:(id:string)=>void;label:string;
}) {
 return <nav aria-label={label} className="flex flex-wrap gap-1 border-b border-line pb-1">
  {tabs.map(t=><button key={t.id} type="button" aria-current={t.id===value?"page":undefined}
    onClick={()=>onChange(t.id)}
    className={"inline-flex min-h-10 items-center justify-center gap-1 rounded-lg px-2 text-[12px] sm:gap-1.5 sm:px-3 sm:text-[13px] font-medium transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink "+(t.id===value?"bg-wash text-ink":"text-muted hover:bg-wash/70 hover:text-ink")}>
    {t.icon&&<span className="hidden sm:inline-flex">{t.icon}</span>}{t.name}{!!t.badge&&<span className="rounded-full bg-solid px-1.5 text-[10px] text-solid-fg">{t.badge>99?"99+":t.badge}</span>}
  </button>)}
 </nav>;
}
