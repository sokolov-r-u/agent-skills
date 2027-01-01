// Only race operations whose effects are read-only or fenced by this same
// signal. Role sessions cannot mutate Git except through fenced tool callbacks.
export async function bounded<T>(signal: AbortSignal, task: () => Promise<T>, discard?: (value: T) => void | Promise<void>): Promise<T> {
  signal.throwIfAborted();
  const { promise, resolve, reject } = Promise.withResolvers<T>();
  const abort = () => reject(signal.reason);
  signal.addEventListener('abort', abort, { once: true });
  try {
    void Promise.resolve().then(() => {
      signal.throwIfAborted();
      return task();
    }).then(value => {
      if (signal.aborted) return discard?.(value);
      resolve(value);
    }, reject).catch(reject);
    return await promise;
  } finally { signal.removeEventListener('abort', abort); }
}

export const until = (deadline: number, signal?: AbortSignal) => {
  const timer = AbortSignal.timeout(Math.max(0, deadline - Date.now()));
  return signal ? AbortSignal.any([signal, timer]) : timer;
};
