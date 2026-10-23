"use client";
// "hace 12 min" calculado EN EL NAVEGADOR: la hora actual no se puede fijar
// al prerenderizar la página en el servidor (cambiaría entre visitas).
// Se actualiza cada minuto.

import { useEffect, useState } from "react";

import { relativeTime } from "@/lib/format";

export function RelativeTime({ iso, prefix = "" }: { iso: string; prefix?: string }) {
  const [text, setText] = useState<string | null>(null);

  useEffect(() => {
    const update = () => setText(relativeTime(iso));
    update();
    const t = setInterval(update, 60_000);
    return () => clearInterval(t);
  }, [iso]);

  return (
    <time dateTime={iso} suppressHydrationWarning>
      {text ? `${prefix}${text}` : ""}
    </time>
  );
}
