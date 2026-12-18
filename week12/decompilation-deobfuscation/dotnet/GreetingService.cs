namespace DotNetDemo
{
    public class GreetingService
    {
        public string CreateGreeting(Person person)
        {
            return "Hello, " + person.Name + "! You are " + person.Age + " years old.";
        }
    }
}
