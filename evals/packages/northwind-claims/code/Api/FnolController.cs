using Microsoft.AspNetCore.Mvc;

namespace Northwind.Claims.Api;

[Route("api/fnol")]
public class FnolController : ControllerBase
{
    [HttpPost]
    public IActionResult Create() => Ok(new { claimId = "claim-1" });
}
