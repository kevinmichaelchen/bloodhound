---
title: Find a trace
description: Search traces by any span or resource attribute, in the web UI, on the command line or over HTTP.
icon: search
---

Every condition is an exact `key=value` match on a span attribute or a resource attribute. You can combine them with a service, a time range and errors only.

:::tabs
::tab[Web UI]
Open the **Traces** tab and write the conditions in the search field. Put quotes around a value that has spaces:

```txt
app.org.id=org_1 app.workflow.id="nightly import"
```

Clicking a value in the span inspector searches for it.
::tab[Command line]
```sh
bloodhound query traces --attr app.org.id=org_1 --service web --errors --since 15m
```
::tab[HTTP]
```sh
curl 'http://127.0.0.1:4318/api/traces?attr=app.org.id%3Dorg_1&service=web&status=error'
```
:::

A trace matches when, for each condition, at least one of its spans meets it. Different spans may meet different conditions.

## Limits

- A key that contains `=` cannot be searched.
- Arrays and maps have no searchable value.
- The first 256 attributes of a span or resource are indexed.
- With `--redact`, hidden attributes cannot be searched, so nobody can confirm a guess.

## Span links

Links to other traces are shown in the span inspector. Click one to open that trace.
