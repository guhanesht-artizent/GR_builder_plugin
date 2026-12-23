using Microsoft.AspNetCore.Mvc;

namespace Acme.Lending.Api;

[Route("api/users")]
public class UsersController : ControllerBase
{
    [HttpGet("{id}")]
    public IActionResult Get(int id) => Ok(new { id });

    // No bulk-update action — contradicts "API supports bulk update"
}
