public class Main {

    public static void main(String[] args) {
        Person person = new Person("Alice", 30);
        GreetingService greetingService = new GreetingService();
        System.out.println(greetingService.createGreeting(person));
    }
}
