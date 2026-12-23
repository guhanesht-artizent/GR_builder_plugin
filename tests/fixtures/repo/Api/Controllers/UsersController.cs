using Microsoft.AspNetCore.Mvc;

namespace Demo.Api.Controllers;

[Route("users")]
public class UsersController : ControllerBase
{
    [HttpGet]
    public IActionResult List() => Ok();

    [HttpGet("{id}")]
    public IActionResult Get(long id) => Ok();

    [HttpPost]
    public IActionResult Create() => Ok();
}
