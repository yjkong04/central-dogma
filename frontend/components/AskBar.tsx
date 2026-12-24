import styles from "./AskBar.module.css";

export function AskBar({
  value,
  onChange,
  onAsk,
  disabled = false,
  placeholder,
  scope,
  onClearScope,
}: {
  value: string;
  onChange: (question: string) => void;
  onAsk: (question: string) => void;
  disabled?: boolean;
  placeholder: string;
  /** Name of the one paper questions are limited to, if any. */
  scope?: string | null;
  onClearScope?: () => void;
}) {
  const question = value.trim();
  const ready = question.length >= 3 && !disabled;
  const form = (
    <form
      className={styles.bar}
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready) onAsk(question);
      }}
    >
      <input
        className={styles.input}
        aria-label="Your question"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        enterKeyHint="search"
      />
      <button className={styles.button} type="submit" disabled={!ready}>
        Ask
      </button>
    </form>
  );
  if (!scope) return form;
  return (
    <div>
      <p className={styles.scope}>
        <span className={styles.scopeName}>
          Asking about <strong>{scope}</strong>
        </span>
        <button type="button" onClick={onClearScope}>
          Ask the whole collection instead
        </button>
      </p>
      {form}
    </div>
  );
}
