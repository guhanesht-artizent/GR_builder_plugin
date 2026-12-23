using Microsoft.AspNetCore.Mvc;

namespace Northwind.Claims.Api;

[Route("api/claims")]
public class ClaimsController : ControllerBase
{
    [HttpGet("{id}")]
    public IActionResult Get(string id) => Ok(new { id });

    // No photo bulk-upload action — contradicts "API supports photo bulk upload"
}
