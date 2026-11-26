"""Maintenance-only DEV-04 stimulus for the fixture's registered creation form."""

from urllib.parse import urlsplit


def submit_fixture_pair(form, origin: str, *, timeout: int = 10_000):
    address = urlsplit(origin)
    if address.scheme != "http" or address.hostname != "127.0.0.1" or form.page.url != origin + "/items/new":
        raise ValueError("Paired observation requires the local fixture creation page")
    # The same fixed two submissions used by the P2.3 development fixture.
    return form.evaluate("""async (form, timeout) => {
        if (form.action !== location.origin + '/items' || form.method !== 'post') return [];
        const body = new URLSearchParams(new FormData(form)).toString();
        const signal = AbortSignal.timeout(timeout);
        const submit = () => fetch('/items', {method: 'POST', body, signal,
            headers: {'Content-Type': 'application/x-www-form-urlencoded'}}).then(r => r.status);
        return Promise.all([submit(), submit()]);
    }""", timeout, timeout=timeout)
