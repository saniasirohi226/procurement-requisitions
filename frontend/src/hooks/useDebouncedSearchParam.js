import { useEffect, useState } from 'react';
import { useNavigationType } from 'react-router-dom';

/**
 * Sync a text input with a URL search param using a debounced update.
 * Resets uncommitted text on Back/Forward navigation or explicit clear,
 * and cleans up pending timers on input changes, URL changes, or unmount.
 */
export function useDebouncedSearchParam(
  paramName,
  searchParams,
  setSearchParams,
  resetVersion,
  delayMs = 400
) {
  const urlValue = searchParams.get(paramName) || '';
  const searchParamsKey = searchParams.toString();
  const navigationType = useNavigationType();
  const [value, setValue] = useState(urlValue);

  useEffect(() => {
    setValue(urlValue);
  }, [urlValue, resetVersion]);

  useEffect(() => {
    if (navigationType === 'POP') {
      setValue(urlValue);
    }
  }, [navigationType, searchParamsKey, urlValue]);

  useEffect(() => {
    const trimmedInput = value.trim();
    const trimmedUrl = urlValue.trim();
    if (trimmedInput === trimmedUrl) {
      return undefined;
    }

    const timer = setTimeout(() => {
      setSearchParams((prev) => {
        const next = new URLSearchParams(prev);
        if (trimmedInput) {
          next.set(paramName, trimmedInput);
        } else {
          next.delete(paramName);
        }
        next.delete('page');
        return next;
      });
    }, delayMs);

    return () => clearTimeout(timer);
  }, [value, urlValue, searchParamsKey, paramName, setSearchParams, delayMs]);

  const commitNow = () => {
    const trimmedInput = value.trim();
    if (trimmedInput === urlValue.trim()) {
      return;
    }
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (trimmedInput) {
        next.set(paramName, trimmedInput);
      } else {
        next.delete(paramName);
      }
      next.delete('page');
      return next;
    });
  };

  return [value, setValue, commitNow];
}
