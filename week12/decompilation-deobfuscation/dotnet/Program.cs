using System;

namespace DotNetDemo
{
    public class Program
    {
        public static void Main(string[] args)
        {
            Person person = new Person("Alice", 30);
            GreetingService greetingService = new GreetingService();
            Console.WriteLine(greetingService.CreateGreeting(person));
        }
    }
}
