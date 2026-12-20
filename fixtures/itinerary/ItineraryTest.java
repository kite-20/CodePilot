import java.util.*;

public final class ItineraryTest {
    public static void main(String[] args) {
        Object actual0 = Itinerary.back(new String[]{"A","B"});
        if (!Objects.equals(actual0, "B/A")) {
            throw new AssertionError("Itinerary case 0: expected " + "B/A" + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
