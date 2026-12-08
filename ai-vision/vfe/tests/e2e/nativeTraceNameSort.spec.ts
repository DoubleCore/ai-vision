import { expect, test } from "@playwright/test"
import { mcpPage, prepare, uiText } from "./traceLabs.fixtures"

test("desktop Native Trace Name sort orders across pages and can recover from capacity limits", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await prepare(page)
  await mcpPage(page, { navigate: false })

  const names = ["A", "Z", ..."BCDEFGHIJKLMNOPQRSTU"]
  const traces = names.map((name, index) => ({
    trace_id: `trace-${name.toLowerCase()}`,
    name,
    status_code: 1,
    span_count: 1,
    start_time_unix_nano: new Date(
      Date.UTC(2026, 10, 13, 0, index)
    ).toISOString(),
  }))
  const requests: { orderBy: string; page: number; limit: number }[] = []
  let nameSortOverCapacity = false
  await page.route("**/api/v1/spaces/space-a/signoz/traces/list", (route) => {
    const request = route.request().postDataJSON() as (typeof requests)[number]
    requests.push(request)
    const [field, direction] = request.orderBy.split(".")
    if (nameSortOverCapacity && field === "name") {
      return route.fulfill({
        status: 413,
        json: { code: 3036, message: "Trace query exceeds capacity" },
      })
    }
    const sortKey = field === "name" ? "name" : "start_time_unix_nano"
    const sorted = [...traces].sort((a, b) => {
      const comparison = a[sortKey].localeCompare(b[sortKey])
      return direction === "asc" ? comparison : -comparison
    })
    const offset = (request.page - 1) * request.limit
    return route.fulfill({
      json: {
        code: 0,
        data: {
          data: sorted.slice(offset, offset + request.limit),
          facets: { env: [], scene: [], username: [], tags: [] },
          meta: {
            page: request.page,
            limit: request.limit,
            totalItems: sorted.length,
            totalPages: Math.ceil(sorted.length / request.limit),
            complete: true,
            environmentFacetsComplete: true,
          },
        },
      },
    })
  })
  await page.route("**/signoz/traces/io", (route) =>
    route.fulfill({ json: { code: 0, data: { data: [] } } })
  )

  const query = new URLSearchParams({
    spaceId: "space-a",
    agent: "Codex",
    agent_uuid: "agent",
    from: "2026-11-13T00:00:00.000Z",
    to: "2026-11-13T01:00:00.000Z",
  })
  await page.goto(`/trace?${query}`)
  const rows = page.getByRole("table").locator("tbody tr")
  const firstName = rows
    .first()
    .getByRole("cell")
    .getByText(/^[A-Z]$/, {
      exact: true,
    })
  const next = page.getByRole("link", {
    name: uiText("en-US", "common.next"),
    exact: true,
  })
  const nameSort = page.getByRole("button", {
    name: uiText("en-US", "traceLabels.name"),
    exact: true,
  })
  await expect(rows).toHaveCount(20)
  await expect(firstName).toHaveText("U")

  await next.click()
  await expect(rows).toHaveCount(2)
  await expect(firstName).toHaveText("Z")
  await nameSort.click()
  await expect
    .poll(() => requests.at(-1))
    .toMatchObject({
      orderBy: "name.desc",
      page: 1,
      limit: 20,
    })
  await expect(rows).toHaveCount(20)
  await expect(firstName).toHaveText("Z")

  await next.click()
  await expect(rows).toHaveCount(2)
  await expect(firstName).toHaveText("B")
  await nameSort.click()
  await expect
    .poll(() => requests.at(-1))
    .toMatchObject({
      orderBy: "name.asc",
      page: 1,
      limit: 20,
    })
  await expect(rows).toHaveCount(20)
  await expect(firstName).toHaveText("A")

  nameSortOverCapacity = true
  await next.click()
  const sortByTime = page.getByRole("button", {
    name: uiText("en-US", "traceFilters.sortByTime"),
    exact: true,
  })
  await expect(sortByTime).toBeVisible()
  await expect(
    page.getByText(uiText("en-US", "traceFilters.nameSortCapacity"))
  ).toBeVisible()
  await sortByTime.click()
  await expect(rows).toHaveCount(20)
  await expect(firstName).toHaveText("U")
})
