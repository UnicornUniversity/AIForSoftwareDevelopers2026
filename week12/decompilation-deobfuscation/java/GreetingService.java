public class GreetingService {

    public String createGreeting(Person person) {
        return "Hello, " + person.getName() + "! You are " + person.getAge() + " years old.";
    }
}
