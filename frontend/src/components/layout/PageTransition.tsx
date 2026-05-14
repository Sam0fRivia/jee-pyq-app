"use client";

import { usePathname } from "next/navigation";
import React from "react";

/**
 * Route enter animation — CSS only, no framer-motion.
 * Each pathname change re-mounts the div (new key), triggering the
 * .route-enter keyframe: 8px lift + 220ms fade-in.
 * No exit animation = no hold, no flicker.
 */
export const PageTransition = ({ children }: { children: React.ReactNode }) => {
  const pathname = usePathname();
  return (
    <div key={pathname} className="route-enter">
      {children}
    </div>
  );
};
