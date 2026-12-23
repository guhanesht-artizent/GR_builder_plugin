using Microsoft.AspNetCore.Mvc;

namespace Acme.Lending.Api;

[Route("api/export")]
public class ExportController : ControllerBase
{
    [HttpGet]
    public IActionResult Export() => Ok(new { format = "csv" });
}
