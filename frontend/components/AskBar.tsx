import styles from "./AskBar.module.css";

export function AskBar({
  value,
  onChange,
  onAsk,
  disabled = false,
  placeholder,
}: {
  value: string;
  onChange: (question: string) => void;
  onAsk: (question: string) => void;
  disabled?: boolean;
  placeholder: string;
}) {
  const question = value.trim();
  const ready = question.length >= 3 && !disabled;
  return (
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
}
