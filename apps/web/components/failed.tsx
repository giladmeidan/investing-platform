import type { ReactNode } from "react";
import { Time } from "./time";

type Reading = { tried_at: string | null; read_at: string | null };

/** Above what is from before a reading that failed. */
export function Failed(props: { what: string; reading: Reading; children: ReactNode }) {
  const { what, reading, children } = props;
  return (
    <p
      role="status"
      className="border-b border-bad/40 bg-bad/10 px-4 py-2 text-sm sm:px-6"
    >
      <strong className="font-semibold text-bad">
        The {what}
        {reading.tried_at && (
          <>
            {" of "}
            <Time at={reading.tried_at} />
          </>
        )}{" "}
        failed.
      </strong>{" "}
      {children}{" "}
      {reading.read_at && (
        <>
          What you see is from <Time at={reading.read_at} />.
        </>
      )}
    </p>
  );
}
