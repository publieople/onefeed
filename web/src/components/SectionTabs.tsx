import type { ReactNode } from "react";
import PillRail from "./ui/PillRail";

/** Route-backed secondary navigation. Native buttons keep Tab/Enter keyboard access. */
export default function SectionTabs({tabs,value,onChange,label}:{
 tabs:{id:string;name:string;icon?:ReactNode;badge?:number}[];
 value:string;onChange:(id:string)=>void;label:string;
}) {
 return <PillRail as="nav" label={label} value={value} className="of-segmented w-full sm:w-fit">
  {tabs.map(t=><button key={t.id} data-pill-value={t.id} type="button" aria-current={t.id===value?"page":undefined}
    onClick={()=>onChange(t.id)}
    className="of-choice min-h-11 flex-1 whitespace-nowrap px-1.5 text-[12px] sm:flex-none sm:px-4 sm:text-[13px]">
    {t.icon&&<span className="hidden sm:inline-flex">{t.icon}</span>}{t.name}{!!t.badge&&<span className="rounded-full bg-solid px-1.5 text-[10px] text-solid-fg">{t.badge>99?"99+":t.badge}</span>}
  </button>)}
 </PillRail>;
}
