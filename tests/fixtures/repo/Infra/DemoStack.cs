using Amazon.CDK;

namespace Demo.Infra;

public sealed class DemoStack : Stack
{
    public DemoStack(Construct scope, string id) : base(scope, id)
    {
    }
}

public class UsersNestedStack : NestedStack
{
    public UsersNestedStack(Construct scope, string id) : base(scope, id)
    {
    }
}
