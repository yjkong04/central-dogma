import { useEffect, useState } from "react";
import styles from "./LoadingState.module.css";

const SLOW_AFTER_MS = 6000;

export function LoadingState() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(t);
  }, []);
  return (
    <div className={styles.loading}>
      <p role="status" className={styles.text}>
        {slow
          ? "Still searching. The first question after a quiet period can take longer."
          : "Searching the papers…"}
      </p>
      <div aria-hidden="true" className={styles.lines}>
        <span /><span /><span /><span />
      </div>
    </div>
  );
}
